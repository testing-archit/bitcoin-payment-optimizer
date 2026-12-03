import { PageHeader } from "@/components/page-header";
import { ScenarioBuilder } from "@/components/scenario-builder";
export default function ScenariosPage() { return <><PageHeader label="Simulated input assumptions" title="Scenario" accent="builder" description="Set controlled payment conditions, then save a simulated world you can replay from its seed." /><ScenarioBuilder /></>; }
