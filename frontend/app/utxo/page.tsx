import { PageHeader } from "@/components/page-header";
import { UtxoWorkbench } from "@/components/utxo-workbench";
export default function UtxoPage() { return <><PageHeader label="Measured algorithm outputs" title="UTXO" accent="coin selection" description="Watch Greedy, Branch-and-Bound and the weighted optimizer pick coins from the same synthetic wallet at the same fee rate." /><UtxoWorkbench /></>; }
