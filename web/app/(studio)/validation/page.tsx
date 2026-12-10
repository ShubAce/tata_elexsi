import type { Metadata } from "next";
import { ValidationView } from "@/components/validation/view";

export const metadata: Metadata = {
  title: "Validation",
  description: "Seeded-defect evaluation of the blind verifier: exact 95 % bounds against the go-live gate, with every caveat.",
};

export default function Page() {
  return <ValidationView />;
}
