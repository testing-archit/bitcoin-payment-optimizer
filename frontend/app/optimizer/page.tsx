import { PaymentOptimizer } from "@/components/payment-optimizer";
import { PageHeader } from "@/components/page-header";
export default function OptimizerPage() { return <><PageHeader label="Decision workspace" title="Payment" accent="optimizer" description="Generate every complete strategy, normalise its metrics within the scenario, find the Pareto frontier and rank by your priorities." /><PaymentOptimizer /></>; }
