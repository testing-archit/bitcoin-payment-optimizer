import { PageHeader } from "@/components/page-header";
import { TestnetWorkbench } from "@/components/testnet-workbench";
export default function TestnetPage() { return <><PageHeader label="Live test network · coins have no monetary value" title="Real transactions," accent="our algorithms" description="Our selectors run on real test-network coins at a fee rate estimated from the live mempool. You approve one selection, then the backend signs it and broadcasts it to the network." /><TestnetWorkbench /></>; }
