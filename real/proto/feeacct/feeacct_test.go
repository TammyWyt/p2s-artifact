package feeacct

import (
	"math/big"
	"testing"
)

func TestValidEscrow(t *testing.T) {
	g := func(n int64) *big.Int { return big.NewInt(n * 1e9) }
	cases := []struct {
		phi            uint64
		cap, base, flr *big.Int
		want           bool
	}{
		{2000, g(2), g(10), g(1), true},  // 2 gwei >= 0.2 * 10 gwei
		{2000, g(1), g(10), g(1), false}, // 1 gwei < 2 gwei
		{2000, g(1), g(1), g(10), false}, // the floor binds when it exceeds the base fee
		{2000, g(2), g(1), g(10), true},
		{10000, g(10), g(10), nil, true}, // phi = 1
	}
	for i, c := range cases {
		if got := ValidEscrow(c.phi, c.cap, c.base, c.flr); got != c.want {
			t.Errorf("case %d: got %v, want %v", i, got, c.want)
		}
	}
	if f := ReservationFee(2000, 150000, g(10)); f.Cmp(new(big.Int).Mul(big.NewInt(150000), g(2))) != 0 {
		t.Errorf("F_res = %s", f)
	}
}
