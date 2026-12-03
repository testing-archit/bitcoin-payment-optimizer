import { DemoPresentation } from "@/components/demo-presentation";
import { PageHeader } from "@/components/page-header";
export default function DemoPage() {
  return <><PageHeader label="Presentation mode" title="Guided" accent="live demo" description="Runs the full pipeline live on a simulated world and walks through it slide by slide. Built for presenting." /><DemoPresentation /></>;
}
