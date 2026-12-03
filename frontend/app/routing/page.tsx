import { PageHeader } from "@/components/page-header";
import { RoutingWorkbench } from "@/components/routing-workbench";
export default function RoutingPage() { return <><PageHeader label="Graph search & model predictions" title="Lightning" accent="routing" description="Search only enabled channels with enough simulated liquidity, then watch the payment travel along the chosen route." /><RoutingWorkbench /></>; }
