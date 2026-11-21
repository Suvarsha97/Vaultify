import { Construction } from "lucide-react";
import { EmptyState } from "../components/ui.jsx";

export default function ComingSoon({ title, part }) {
  return (
    <div className="card">
      <EmptyState icon={Construction} title={title}>
        This screen is built in {part || "a later part"}.
      </EmptyState>
    </div>
  );
}