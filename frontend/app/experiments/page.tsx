import { ExperimentsWorkbench } from "@/components/experiments-workbench";
import { PageHeader } from "@/components/page-header";
export default function ExperimentsPage() { return <><PageHeader label="Actual aggregate statistics" title="Fair" accent="experiments" description="Run repeated benchmarks. Each seed generates one scenario, and every selected algorithm runs on it before the next seed." /><ExperimentsWorkbench /></>; }
