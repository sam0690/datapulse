import { redirect } from "next/navigation";

export default function Home() {
  redirect("/pipelines"); // becomes /dashboard in Phase 5
}
