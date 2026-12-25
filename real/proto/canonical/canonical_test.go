package canonical

import (
	"crypto/ecdsa"
	"math/big"
	"testing"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/p2s/proto/commit"
	"github.com/p2s/proto/forkbind"
	"github.com/p2s/proto/wire"
)

// slotFixture is one slot: S1(t) with n PHTs from one sender, their openings,
// and a committee of N seats.
type slotFixture struct {
	s1       *wire.B1
	phts     []*wire.PHT
	openings map[int]Opening
	seatKeys []*ecdsa.PrivateKey
	c        *Committee
}

func newSlot(t testing.TB, n, seats int) *slotFixture {
	t.Helper()
	sender, _ := crypto.GenerateKey()
	addr := crypto.PubkeyToAddress(sender.PublicKey)
	to := common.HexToAddress("0x7a250d5630b4cf539739df2c5dacb4c659f2488d")
	f := &slotFixture{openings: make(map[int]Opening)}
	mts := make([]*wire.MT, n)
	f.s1 = &wire.B1{Number: 7, Parent: common.HexToHash("0x01"), Timestamp: 84}
	for i := 0; i < n; i++ {
		salt := commit.RandSalt()
		val, data := big.NewInt(int64(1e15*(i+1))), append([]byte{0x38, 0xed, 0x17, 0x39}, make([]byte, 32*8)...)
		c := commit.Commit(commit.Binding{Sender: addr, ChainID: commit.MainnetChainID, Nonce: uint64(i)}, to, val, data, 150000, salt)
		p := &wire.PHT{Sender: addr, Nonce: uint64(i), GasFeeCap: big.NewInt(2e9), GasTipCap: big.NewInt(1e9), GasLimit: 150000, Commitment: c}
		f.phts = append(f.phts, p)
		f.s1.Order = append(f.s1.Order, p.Hash())
		mts[i] = &wire.MT{Ref: p.Hash(), Recipient: to, Value: val, CallData: data, GasLimit: 150000, Salt: salt}
	}
	h := f.s1.Hash()
	for i, m := range mts {
		sig, err := forkbind.Sign(sender, m.Ref, h, m)
		if err != nil {
			t.Fatal(err)
		}
		f.openings[i] = Opening{Pos: i, MT: m, Sig: sig}
	}
	var addrs []common.Address
	for i := 0; i < seats; i++ {
		k, _ := crypto.GenerateKey()
		f.seatKeys = append(f.seatKeys, k)
		addrs = append(addrs, crypto.PubkeyToAddress(k.PublicKey))
	}
	var err error
	if f.c, err = NewCommittee(addrs); err != nil {
		t.Fatal(err)
	}
	return f
}

func (f *slotFixture) bits(pos ...int) Bitmap {
	b := NewBitmap(len(f.s1.Order))
	for _, p := range pos {
		b.Set(p)
	}
	return b
}

func (f *slotFixture) report(t testing.TB, seat int, b Bitmap) *Report {
	t.Helper()
	r, err := SignReport(f.seatKeys[seat], f.s1.Number, f.s1.Hash(), b)
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func (f *slotFixture) pool(t testing.TB, rs ...*Report) *Pool {
	t.Helper()
	p := NewPool(f.c, f.s1.Number, f.s1.Hash(), len(f.s1.Order))
	for _, r := range rs {
		if _, err := p.Add(r); err != nil {
			t.Fatal(err)
		}
	}
	return p
}

// Proposition 2(1): an honest proposer's block is viable for every honest
// validator. N = 4, f = 1; three honest seats verified positions 0 and 1 by the
// deadline, and position 2 arrived late at one of them. Each honest validator's
// L_v at the deadline is a subset of what the proposer holds at the boundary.
func TestHonestDeclarationValidAndViable(t *testing.T) {
	f := newSlot(t, 3, 4)
	r0, r1 := f.report(t, 0, f.bits(0, 1, 2)), f.report(t, 1, f.bits(0, 1))
	r2, r3 := f.report(t, 2, f.bits(0, 1)), f.report(t, 3, f.bits()) // seat 3 Byzantine, reports nothing
	prop := f.pool(t, r0, r1, r2, r3)
	d, err := Declare(prop, f.openings)
	if err != nil {
		t.Fatal(err)
	}
	if err := Validate(f.c, f.s1, f.phts, d); err != nil {
		t.Fatalf("honest declaration invalid: %v", err)
	}
	if !d.E.Has(0) || !d.E.Has(1) || d.E.Has(2) {
		t.Fatalf("E_t = %v, want {0,1}", d.E)
	}
	if len(d.Reports) != f.c.Threshold() {
		t.Errorf("agreeing honest reports: carried %d, want f+1 = %d", len(d.Reports), f.c.Threshold())
	}
	for _, lv := range []Bitmap{f.pool(t, r0, r1).Backed(), f.pool(t, r1, r2, r3).Backed(), f.pool(t, r0).Backed()} {
		if !AttestViable(d, lv) {
			t.Fatalf("honest validator with L_v %v rejects the honest block", lv)
		}
	}
}

// Proposition 2(2), the attack the filter closes: a Byzantine proposer drops a
// reveal that every honest validator verified in time. Its declaration is
// valid (every bit it sets is backed), but no honest validator attests to it,
// so with only the Byzantine votes it is dropped from every honest tree after
// its slot, and a second Byzantine proposer has nothing honest to build on.
func TestDroppedTimelyRevealNonViable(t *testing.T) {
	f := newSlot(t, 3, 4)
	r0, r1, r2 := f.report(t, 0, f.bits(0, 1, 2)), f.report(t, 1, f.bits(0, 1, 2)), f.report(t, 2, f.bits(0, 1, 2))
	byz := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(0, 1),
		Openings: []Opening{f.openings[0], f.openings[1]}, Reports: []*Report{r0, r1}}
	if err := Validate(f.c, f.s1, f.phts, byz); err != nil {
		t.Fatalf("an under-declaring E_t passes the upper bound, got %v", err)
	}
	for _, lv := range []Bitmap{f.pool(t, r0, r1).Backed(), f.pool(t, r1, r2).Backed(), f.pool(t, r0, r2).Backed()} {
		if AttestViable(byz, lv) {
			t.Fatal("an honest validator attests to a block dropping a timely reveal")
		}
	}
	// Attestation committee of 30 equal weights, 9 Byzantine (below a third).
	if Kept(9, 30) {
		t.Fatal("block kept on Byzantine head votes alone")
	}
}

// Proposition 2(5): honest validators that disagree during slot t+1 agree after
// it. A Byzantine proposer omits a reveal that only some honest validators
// backed by 8 s; those attest, the rest do not, and from slot t+2 on all apply
// the same vote test, which no longer reads L_v.
func TestSplitResolvedAfterSlot(t *testing.T) {
	f := newSlot(t, 3, 4)
	r0, r1 := f.report(t, 0, f.bits(0, 1, 2)), f.report(t, 1, f.bits(0, 1))
	r2, r3 := f.report(t, 2, f.bits(0, 1)), f.report(t, 3, f.bits(2)) // seat 3 Byzantine backs 2 for some
	byz := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(0, 1),
		Openings: []Opening{f.openings[0], f.openings[1]}, Reports: []*Report{r1, r2}}
	if err := Validate(f.c, f.s1, f.phts, byz); err != nil {
		t.Fatal(err)
	}
	rejecter := f.pool(t, r0, r1, r2, r3).Backed() // holds f+1 reports for position 2
	acceptor := f.pool(t, r0, r1, r2).Backed()     // the Byzantine report reached it late
	if AttestViable(byz, rejecter) || !AttestViable(byz, acceptor) {
		t.Fatalf("expected a split during the slot: rejecter %v, acceptor %v", rejecter, acceptor)
	}
	// After the slot the verdict depends only on the relayed votes, the same
	// for every honest validator: 11 head votes of 30 keep it for all, 10 for none.
	if !Kept(10+1, 30) || Kept(10, 30) {
		t.Fatal("vote test not strictly above a third")
	}
}

// Proposition 2(3): a bit backed only by the f Byzantine seats, or by keys
// outside the committee, or without a verifying opening, makes the block invalid.
func TestUpperBound(t *testing.T) {
	f := newSlot(t, 3, 4)
	r0, r1 := f.report(t, 0, f.bits(0)), f.report(t, 1, f.bits(0))
	rb := f.report(t, 3, f.bits(0, 2)) // Byzantine seat backs position 2 alone
	inject := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(0, 2),
		Openings: []Opening{f.openings[0], f.openings[2]}, Reports: []*Report{r0, r1, rb}}
	if Validate(f.c, f.s1, f.phts, inject) == nil {
		t.Error("bit with f signers accepted")
	}
	outsider, _ := crypto.GenerateKey()
	ro, _ := SignReport(outsider, f.s1.Number, f.s1.Hash(), f.bits(0, 2))
	inject.Reports = append(inject.Reports, ro)
	if Validate(f.c, f.s1, f.phts, inject) == nil {
		t.Error("report from a non-seat accepted")
	}
	noOpen := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(0), Reports: []*Report{r0, r1}}
	if Validate(f.c, f.s1, f.phts, noOpen) == nil {
		t.Error("set bit without opening accepted")
	}
	// An opening signed for a competing S1 does not open against this one.
	other := *f.s1
	other.Timestamp++
	m := f.openings[0].MT
	key, _ := crypto.GenerateKey()
	sig, _ := forkbind.Sign(key, m.Ref, other.Hash(), m)
	replay := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(0),
		Openings: []Opening{{Pos: 0, MT: m, Sig: sig}}, Reports: []*Report{r0, r1}}
	if Validate(f.c, f.s1, f.phts, replay) == nil {
		t.Error("opening bound to another S1 accepted")
	}
	stale := &Declaration{Slot: f.s1.Number + 1, S1: f.s1.Hash(), E: f.bits(0),
		Openings: []Opening{f.openings[0]}, Reports: []*Report{r0, r1}}
	if Validate(f.c, f.s1, f.phts, stale) == nil {
		t.Error("declaration for another slot accepted")
	}
}

// Proposition 2(4): an equivocating seat is counted once per position, its
// second report is relayed as evidence, a third is not, and the pair proves it.
func TestEquivocation(t *testing.T) {
	f := newSlot(t, 3, 4)
	a, b, c := f.report(t, 3, f.bits(2)), f.report(t, 3, f.bits(1, 2)), f.report(t, 3, f.bits(0, 2))
	p := NewPool(f.c, f.s1.Number, f.s1.Hash(), 3)
	for i, want := range []bool{true, true, false, false} {
		r := []*Report{a, b, c, a}[i]
		if got, err := p.Add(r); err != nil || got != want {
			t.Fatalf("report %d: relay = %v (%v), want %v", i, got, err, want)
		}
	}
	if p.Backed().Has(2) {
		t.Error("one equivocating seat backed a position alone")
	}
	ev := p.Equivocations()
	if len(ev) != 1 {
		t.Fatalf("got %d equivocations, want 1", len(ev))
	}
	if s, ok := VerifyEquivocation(f.c, ev[0]); !ok || s != f.c.Seats[3] {
		t.Error("equivocation proof rejected")
	}
	if _, ok := VerifyEquivocation(f.c, Equivocation{A: a, B: a}); ok {
		t.Error("identical reports taken as equivocation")
	}
	// Counted with honest reports, the equivocator still adds one signer.
	d := &Declaration{Slot: f.s1.Number, S1: f.s1.Hash(), E: f.bits(2),
		Openings: []Opening{f.openings[2]}, Reports: []*Report{a, b, c}}
	if Validate(f.c, f.s1, f.phts, d) == nil {
		t.Error("three reports from one seat counted as f+1 signers")
	}
}

// Disagreeing honest reports need more than f+1 reports, still at most N.
func TestDeclareCoversDisagreement(t *testing.T) {
	f := newSlot(t, 4, 10) // f = 3, threshold 4
	var rs []*Report
	for s := 0; s < 7; s++ { // seven honest seats, each missed a different position
		b := f.bits(0, 1, 2, 3)
		b[0] &^= 1 << uint(s%4)
		rs = append(rs, f.report(t, s, b))
	}
	d, err := Declare(f.pool(t, rs...), f.openings)
	if err != nil {
		t.Fatal(err)
	}
	if err := Validate(f.c, f.s1, f.phts, d); err != nil {
		t.Fatal(err)
	}
	if len(d.Reports) <= f.c.Threshold() || len(d.Reports) > f.c.N() {
		t.Errorf("carried %d reports, want between f+2 and N", len(d.Reports))
	}
}

func TestBitmap(t *testing.T) {
	b := NewBitmap(150)
	if len(b) != 19 {
		t.Fatalf("150 positions take %d bytes, want 19", len(b))
	}
	b.Set(149)
	if !b.Has(149) || b.Has(148) || !b.wellFormed(150) || b.wellFormed(149) {
		t.Error("bitmap bounds")
	}
	if !NewBitmap(150).SubsetOf(b) || b.SubsetOf(NewBitmap(150)) {
		t.Error("subset")
	}
}
