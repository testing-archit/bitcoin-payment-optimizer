import { CompareShowdown } from "@/components/compare-showdown";
import { PageHeader } from "@/components/page-header";
export default function ComparePage() {
  return <><PageHeader label="Head-to-head" title="Traditional wallet vs" accent="PayGraph" description="A conventional wallet (on-chain only, largest-first coin selection, fixed fee) and the optimizer receive the same simulated payment. Watch both decide, then compare the measured outcome." /><CompareShowdown /></>;
}
