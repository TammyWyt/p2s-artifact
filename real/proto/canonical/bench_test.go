package canonical

import "testing"

// Cost of checking the declaration of E_t that S1(t+1) carries, at the paper's
// evaluated scale: K = 150 positions, N = 1,000 seats, every position set.
// With agreeing honest reports the block carries f+1 = 334 of them; the worst
// case carries N.

func declaration(b *testing.B, all bool) (*slotFixture, *Declaration) {
	f := newSlot(b, 150, 1000)
	full := NewBitmap(150)
	for i := 0; i < 150; i++ {
		full.Set(i)
	}
	p := NewPool(f.c, f.s1.Number, f.s1.Hash(), 150)
	for s := 0; s < f.c.N(); s++ {
		if _, err := p.Add(f.report(b, s, full)); err != nil {
			b.Fatal(err)
		}
	}
	d, err := Declare(p, f.openings)
	if err != nil {
		b.Fatal(err)
	}
	if all {
		d.Reports = p.reports()
	}
	return f, d
}

func benchValidate(b *testing.B, all bool) {
	f, d := declaration(b, all)
	b.ReportMetric(float64(len(d.Reports)), "reports")
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if err := Validate(f.c, f.s1, f.phts, d); err != nil {
			b.Fatal(err)
		}
	}
}

func BenchmarkValidateFPlus1(b *testing.B) { benchValidate(b, false) }
func BenchmarkValidateN(b *testing.B)      { benchValidate(b, true) }

// Per-operation costs a validator pays in one slot at the same scale.

func fullPool(b *testing.B) (*slotFixture, *Pool, []*Report) {
	f := newSlot(b, 150, 1000)
	full := NewBitmap(150)
	for i := 0; i < 150; i++ {
		full.Set(i)
	}
	rs := make([]*Report, f.c.N())
	p := NewPool(f.c, f.s1.Number, f.s1.Hash(), 150)
	for s := range rs {
		rs[s] = f.report(b, s, full)
		if _, err := p.Add(rs[s]); err != nil {
			b.Fatal(err)
		}
	}
	return f, p, rs
}

// One reveal: the commitment opening and the sender's signature binding it to S1.
func BenchmarkVerifyOpening(b *testing.B) {
	f := newSlot(b, 1, 4)
	o, h := f.openings[0], f.s1.Hash()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if !verifyOpening(f.phts[0], f.s1.Order[0], h, o) {
			b.Fatal("opening rejected")
		}
	}
}

func BenchmarkSignReport(b *testing.B) {
	f := newSlot(b, 150, 4)
	bits := f.bits(0, 1, 2)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		f.report(b, 0, bits)
	}
}

// Receiving all N reports of a slot into a fresh pool.
func BenchmarkAddNReports(b *testing.B) {
	f, _, rs := fullPool(b)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		p := NewPool(f.c, f.s1.Number, f.s1.Hash(), 150)
		for _, r := range rs {
			if _, err := p.Add(r); err != nil {
				b.Fatal(err)
			}
		}
	}
}

func BenchmarkBacked(b *testing.B) {
	_, p, _ := fullPool(b)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		p.Backed()
	}
}

func BenchmarkDeclare(b *testing.B) {
	f, p, _ := fullPool(b)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if _, err := Declare(p, f.openings); err != nil {
			b.Fatal(err)
		}
	}
}
