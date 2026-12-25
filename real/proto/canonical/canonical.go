// Package canonical implements the canonical reveal set E_t of slot t.
//
// Each committee seat signs a report: a bitmap over the positions of S1(t)
// marking the openings it received and verified. Every validator closes a
// fast-path set from the reports it holds (agreement.Decide's f+1 rule). The
// next slot's S1(t+1) then declares the canonical set E_t and carries its
// evidence, so the set is checked from the block alone:
//
//   - upper bound (validity rule): every set bit has an opening that verifies
//     against S1(t) (package forkbind) and f+1 distinct committee signers whose
//     reports set it. A block that fails this is invalid for every node.
//   - lower bound (viability filter): an honest validator attests to and builds
//     on S1(t+1) only if L_v, the positions it saw backed by f+1 reports at the
//     reveal deadline, is a subset of E_t, or if more than a third of the
//     committee cast head votes for the block.
//   - slashing: two different reports signed by one seat for one slot are a
//     self-contained proof of equivocation. Honest validators relay each
//     signer's first report and its first conflicting one.
//
// Reports are signed here with secp256k1 ECDSA from go-ethereum; a deployment
// would aggregate BLS signatures as Ethereum's attestations do. The rules do
// not depend on the signature scheme.
package canonical

import (
	"bytes"
	"crypto/ecdsa"
	"encoding/binary"
	"errors"
	"fmt"
	mbits "math/bits"
	"sort"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/p2s/proto/forkbind"
	"github.com/p2s/proto/wire"
)

// ReportDomain separates report signatures from every other signed message.
const ReportDomain = "P2S-report-v1"

// Bitmap marks positions of S1(t); bit i is position i (LSB first in each byte).
type Bitmap []byte

// NewBitmap returns an empty bitmap over n positions.
func NewBitmap(n int) Bitmap { return make(Bitmap, (n+7)/8) }

// Set marks position i.
func (b Bitmap) Set(i int) { b[i/8] |= 1 << uint(i%8) }

// Has reports whether position i is marked.
func (b Bitmap) Has(i int) bool { return i >= 0 && i/8 < len(b) && b[i/8]&(1<<uint(i%8)) != 0 }

// SubsetOf reports whether every position marked in b is marked in o.
func (b Bitmap) SubsetOf(o Bitmap) bool {
	for i := range b {
		var oi byte
		if i < len(o) {
			oi = o[i]
		}
		if b[i]&^oi != 0 {
			return false
		}
	}
	return true
}

// wellFormed reports whether b has the length for n positions and no bit past n.
func (b Bitmap) wellFormed(n int) bool {
	if len(b) != (n+7)/8 {
		return false
	}
	for i := n; i < len(b)*8; i++ {
		if b.Has(i) {
			return false
		}
	}
	return true
}

// Committee is the slot's reporting committee of N seats, f = floor((N-1)/3).
type Committee struct {
	Seats []common.Address
	index map[common.Address]int
}

// NewCommittee builds a committee from distinct seat addresses.
func NewCommittee(seats []common.Address) (*Committee, error) {
	idx := make(map[common.Address]int, len(seats))
	for i, a := range seats {
		if _, dup := idx[a]; dup {
			return nil, fmt.Errorf("duplicate seat %s", a.Hex())
		}
		idx[a] = i
	}
	return &Committee{Seats: seats, index: idx}, nil
}

// N is the number of seats.
func (c *Committee) N() int { return len(c.Seats) }

// F is the number of Byzantine seats tolerated.
func (c *Committee) F() int { return (c.N() - 1) / 3 }

// Threshold is f+1, the number of signers that admits a reveal.
func (c *Committee) Threshold() int { return c.F() + 1 }

// IsSeat reports whether a is a committee member.
func (c *Committee) IsSeat(a common.Address) bool { _, ok := c.index[a]; return ok }

// Report is a seat's signed bitmap over the positions of S1(t).
type Report struct {
	Slot uint64
	S1   common.Hash
	Bits Bitmap
	Sig  []byte
}

// ReportDigest is the hash a seat signs.
func ReportDigest(slot uint64, s1 common.Hash, bits Bitmap) common.Hash {
	var s [8]byte
	binary.BigEndian.PutUint64(s[:], slot)
	return crypto.Keccak256Hash([]byte(ReportDomain), s[:], s1.Bytes(), bits)
}

// SignReport signs bits for slot and S1 hash s1.
func SignReport(key *ecdsa.PrivateKey, slot uint64, s1 common.Hash, bits Bitmap) (*Report, error) {
	sig, err := crypto.Sign(ReportDigest(slot, s1, bits).Bytes(), key)
	if err != nil {
		return nil, err
	}
	return &Report{Slot: slot, S1: s1, Bits: append(Bitmap(nil), bits...), Sig: sig}, nil
}

// Signer recovers the address that signed r.
func (r *Report) Signer() (common.Address, error) {
	pub, err := crypto.SigToPub(ReportDigest(r.Slot, r.S1, r.Bits).Bytes(), r.Sig)
	if err != nil {
		return common.Address{}, err
	}
	return crypto.PubkeyToAddress(*pub), nil
}

func sameReport(a, b *Report) bool {
	return a.Slot == b.Slot && a.S1 == b.S1 && bytes.Equal(a.Bits, b.Bits)
}

// Equivocation is slashing evidence: two different reports by one seat for one slot.
type Equivocation struct{ A, B *Report }

// VerifyEquivocation returns the offending seat if e proves an equivocation.
func VerifyEquivocation(c *Committee, e Equivocation) (common.Address, bool) {
	if e.A == nil || e.B == nil || e.A.Slot != e.B.Slot || sameReport(e.A, e.B) {
		return common.Address{}, false
	}
	sa, errA := e.A.Signer()
	sb, errB := e.B.Signer()
	if errA != nil || errB != nil || sa != sb || !c.IsSeat(sa) {
		return common.Address{}, false
	}
	return sa, true
}

// Pool holds the reports a validator has received for one slot. It keeps each
// signer's first report and its first conflicting one, the two that honest
// validators relay.
type Pool struct {
	c        *Committee
	slot     uint64
	s1       common.Hash
	n        int
	first    map[common.Address]*Report
	conflict map[common.Address]*Report
}

// NewPool starts a report pool for slot over the n positions of the S1 with hash s1.
func NewPool(c *Committee, slot uint64, s1 common.Hash, n int) *Pool {
	return &Pool{c: c, slot: slot, s1: s1, n: n,
		first: make(map[common.Address]*Report), conflict: make(map[common.Address]*Report)}
}

// Add records r and reports whether the validator should relay it: true for a
// signer's first report and for its first conflicting one, false otherwise.
// A report from outside the committee, for another slot or S1, or with a
// malformed bitmap, is rejected with an error.
func (p *Pool) Add(r *Report) (relay bool, err error) {
	if r.Slot != p.slot || r.S1 != p.s1 || !r.Bits.wellFormed(p.n) {
		return false, errors.New("report for another slot, S1, or size")
	}
	s, err := r.Signer()
	if err != nil {
		return false, err
	}
	if !p.c.IsSeat(s) {
		return false, fmt.Errorf("signer %s is not a seat", s.Hex())
	}
	f, ok := p.first[s]
	switch {
	case !ok:
		p.first[s] = r
		return true, nil
	case sameReport(f, r):
		return false, nil
	case p.conflict[s] == nil:
		p.conflict[s] = r
		return true, nil
	default:
		return false, nil
	}
}

// Equivocations returns the slashing evidence the pool holds.
func (p *Pool) Equivocations() []Equivocation {
	var out []Equivocation
	for s, b := range p.conflict {
		out = append(out, Equivocation{A: p.first[s], B: b})
	}
	return out
}

// reports lists every report held, first reports and conflicts.
func (p *Pool) reports() []*Report {
	rs := make([]*Report, 0, len(p.first)+len(p.conflict))
	for _, r := range p.first {
		rs = append(rs, r)
	}
	for _, r := range p.conflict {
		rs = append(rs, r)
	}
	return rs
}

// counts returns, per position, the number of distinct signers with a report
// setting it. A signer counts once per position whatever it equivocates.
func counts(rs []*Report, n int) []int {
	signers := make([]common.Address, len(rs))
	ok := make([]bool, len(rs))
	for i, r := range rs {
		s, err := r.Signer()
		signers[i], ok[i] = s, err == nil
	}
	return countSigned(rs, signers, ok, n)
}

// countSigned is counts with the signers already recovered.
func countSigned(rs []*Report, signers []common.Address, ok []bool, n int) []int {
	seen := make([]map[common.Address]bool, n)
	cnt := make([]int, n)
	for j, r := range rs {
		if !ok[j] {
			continue
		}
		s := signers[j]
		for i := 0; i < n; i++ {
			if !r.Bits.Has(i) {
				continue
			}
			if seen[i] == nil {
				seen[i] = make(map[common.Address]bool)
			}
			if !seen[i][s] {
				seen[i][s] = true
				cnt[i]++
			}
		}
	}
	return cnt
}

// Backed returns the positions backed by f+1 signers in the pool. Taken at the
// reveal deadline it is the validator's L_v; taken at the end of the counting
// window it is its fast-path set.
func (p *Pool) Backed() Bitmap {
	out := NewBitmap(p.n)
	// The pool holds at most two reports per signer, so a signer counts for a
	// position if its first report sets it, or its conflicting one does and
	// the first does not.
	cnt := make([]int, p.n)
	for s, r := range p.first {
		c := p.conflict[s]
		for i := 0; i < p.n; i++ {
			if r.Bits.Has(i) || (c != nil && c.Bits.Has(i)) {
				cnt[i]++
			}
		}
	}
	for i, k := range cnt {
		if k >= p.c.Threshold() {
			out.Set(i)
		}
	}
	return out
}

// Opening is a reveal as S1(t+1) carries it: the MT and the sender's signature
// binding it to S1(t).
type Opening struct {
	Pos int
	MT  *wire.MT
	Sig []byte
}

// Declaration is what S1(t+1) adds for slot t: E_t and its evidence.
type Declaration struct {
	Slot     uint64
	S1       common.Hash // hash of S1(t)
	E        Bitmap
	Openings []Opening
	Reports  []*Report
}

// Declare builds an honest proposer's declaration from its pool: E_t is every
// position it holds backed by f+1 signers, with the openings it has verified
// and a set of reports chosen greedily so that every set bit has f+1 signers.
// When the honest reports agree, f+1 reports suffice; at most N are carried.
func Declare(p *Pool, openings map[int]Opening) (*Declaration, error) {
	e := p.Backed()
	d := &Declaration{Slot: p.slot, S1: p.s1, E: e}
	for i := 0; i < p.n; i++ {
		if !e.Has(i) {
			continue
		}
		o, ok := openings[i]
		if !ok {
			return nil, fmt.Errorf("no opening held for backed position %d", i)
		}
		d.Openings = append(d.Openings, o)
	}
	// Greedy cover: repeatedly take the report that adds the most missing
	// signer-position pairs, one report per signer. open marks the positions
	// that still need signers, so a report's gain is a popcount.
	need := make([]int, p.n)
	open := NewBitmap(p.n)
	for i := 0; i < p.n; i++ {
		if e.Has(i) {
			need[i] = p.c.Threshold()
			open.Set(i)
		}
	}
	signers := make([]common.Address, 0, len(p.first))
	for s := range p.first {
		signers = append(signers, s)
	}
	sort.Slice(signers, func(i, j int) bool { return bytes.Compare(signers[i].Bytes(), signers[j].Bytes()) < 0 })
	used := make([]bool, len(signers))
	for {
		best, bestGain := -1, 0
		for j, s := range signers {
			if used[j] {
				continue
			}
			g, bits := 0, p.first[s].Bits
			for k := range open {
				g += mbits.OnesCount8(bits[k] & open[k])
			}
			if g > bestGain {
				best, bestGain = j, g
			}
		}
		if best < 0 {
			break
		}
		used[best] = true
		r := p.first[signers[best]]
		d.Reports = append(d.Reports, r)
		for i := 0; i < p.n; i++ {
			if need[i] > 0 && r.Bits.Has(i) {
				need[i]--
				if need[i] == 0 {
					open[i/8] &^= 1 << uint(i%8)
				}
			}
		}
	}
	for i, k := range need {
		if k > 0 {
			return nil, fmt.Errorf("position %d lacks first reports from f+1 signers", i)
		}
	}
	return d, nil
}

// verifyOpening checks that o reveals the PHT with hash ref and that its sender
// signed it for the S1 with hash s1.
func verifyOpening(p *wire.PHT, ref, s1 common.Hash, o Opening) bool {
	return o.MT != nil && o.MT.Ref == ref && forkbind.Verify(p, ref, s1, o.MT, o.Sig)
}

// Validate checks a declaration from the block alone, the upper bound every
// node enforces: s1 and its PHTs are S1(t), every set bit has a verifying
// opening, and f+1 distinct committee seats signed reports that set it.
func Validate(c *Committee, s1 *wire.B1, phts []*wire.PHT, d *Declaration) error {
	h := s1.Hash()
	if d.Slot != s1.Number || d.S1 != h {
		return errors.New("declaration for another slot or S1")
	}
	n := len(s1.Order)
	if len(phts) != n {
		return errors.New("PHT list does not match S1")
	}
	for i, p := range phts {
		if p.Hash() != s1.Order[i] {
			return fmt.Errorf("PHT %d does not match S1", i)
		}
	}
	if !d.E.wellFormed(n) {
		return errors.New("malformed E_t")
	}
	opened := make(map[int]bool, len(d.Openings))
	for _, o := range d.Openings {
		if !d.E.Has(o.Pos) || opened[o.Pos] {
			return fmt.Errorf("opening for position %d outside E_t or repeated", o.Pos)
		}
		ref := s1.Order[o.Pos]
		if !verifyOpening(phts[o.Pos], ref, h, o) {
			return fmt.Errorf("bad opening at position %d", o.Pos)
		}
		opened[o.Pos] = true
	}
	signers := make([]common.Address, len(d.Reports))
	valid := make([]bool, len(d.Reports))
	for j, r := range d.Reports {
		if r.Slot != d.Slot || r.S1 != h || !r.Bits.wellFormed(n) {
			return errors.New("report for another slot, S1, or size")
		}
		s, err := r.Signer()
		if err != nil || !c.IsSeat(s) {
			return errors.New("report not signed by a seat")
		}
		signers[j], valid[j] = s, true
	}
	cnt := countSigned(d.Reports, signers, valid, n)
	for i := 0; i < n; i++ {
		if !d.E.Has(i) {
			continue
		}
		if !opened[i] {
			return fmt.Errorf("position %d in E_t has no opening", i)
		}
		if cnt[i] < c.Threshold() {
			return fmt.Errorf("position %d in E_t has %d signers, needs %d", i, cnt[i], c.Threshold())
		}
	}
	return nil
}

// Viability of S1(t+1) enters each honest validator's filtered fork-choice
// tree, the tree LMD-GHOST runs on, in two phases.
//
// AttestViable is the lower bound during slot t+1: an honest validator with
// backed set lv attests to, or builds on, a valid S1(t+1) declaring d only if
// lv is a subset of E_t.
func AttestViable(d *Declaration, lv Bitmap) bool {
	return lv.SubsetOf(d.E)
}

// Kept is the test from slot t+2 on: every honest validator keeps S1(t+1) in
// its tree if and only if more than a third of slot t+1's attestation committee,
// by weight, cast head votes for it. Votes only accumulate and honest validators
// relay them, so all honest validators reach the same verdict within the delay
// bound of the last vote. With the Byzantine weight below a third, a kept block
// drew a vote from an honest validator whose AttestViable passed.
func Kept(headVotes, committee uint64) bool {
	return 3*headVotes > committee
}
