import { MlWorkbench } from "@/components/ml-workbench";
import { PageHeader } from "@/components/page-header";
export default function MlPage() { return <><PageHeader label="Synthetic training data" title="ML reliability" accent="models" description="Train and compare route-success classifiers with held-out evaluation, calibration and permutation feature importance." /><MlWorkbench /></>; }
