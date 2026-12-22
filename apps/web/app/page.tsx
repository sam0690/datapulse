import { redirect } from "next/navigation";

export default function Home() {
  redirect("/incidents"); // becomes /dashboard in Phase 5
}
