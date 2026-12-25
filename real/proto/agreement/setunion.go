// Package agreement implements the f+1 threshold over reveal reports.
//
// Each validator holds the reports of the slot's committee, one bitmap of
// verified openings per seat, and admits every reveal vouched for by at least
// f+1 seats. With N >= 3f+1 and at most f Byzantine seats:
//
//   - completeness: a reveal every honest seat verified appears in >= N-f >=
//     f+1 reports, so a validator holding the honest reports admits it;
//   - no injection: a reveal only Byzantine seats claim appears in <= f
//     reports, below the threshold, so it is excluded.
//
// Validators holding different reports can close different sets. Package
// canonical fixes one set per slot: the next slot's S1 declares it with its
// evidence, and a viability filter keeps blocks that drop a timely reveal out
// of the chain.
package agreement

import "github.com/ethereum/go-ethereum/common"

// Ref identifies a revealed MT (its PHT hash).
type Ref = common.Hash

// QuorumOK reports whether n proposers tolerate f Byzantine faults (n >= 3f+1).
func QuorumOK(n, f int) bool { return f >= 0 && n >= 3*f+1 }

// Decide returns the agreed MT set: every ref vouched for by at least f+1 of the
// reports. reports maps proposer id -> set of refs that proposer broadcast
// (Byzantine proposers may submit arbitrary sets). The result is deterministic
// in the reports, so honest proposers given the same reports agree.
func Decide(f int, reports map[int]map[Ref]struct{}) map[Ref]struct{} {
	counts := make(map[Ref]int)
	for _, set := range reports {
		for r := range set {
			counts[r]++
		}
	}
	decided := make(map[Ref]struct{})
	for r, c := range counts {
		if c >= f+1 {
			decided[r] = struct{}{}
		}
	}
	return decided
}
