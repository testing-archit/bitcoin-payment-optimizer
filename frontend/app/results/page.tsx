import { PageHeader } from "@/components/page-header";
import { ResultsWorkbench } from "@/components/results-workbench";
export default function ResultsPage() { return <><PageHeader label="Measured research outputs" title="Results" accent="browser" description="Review saved aggregate statistics from local experiment runs, chart them, and export CSV or JSON." /><ResultsWorkbench /></>; }
