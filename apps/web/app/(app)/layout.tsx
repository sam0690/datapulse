import { AppHeader } from "@/components/shell/app-header";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppHeader />
      <main id="top" className="wrap pb-24 pt-[calc(var(--nav)+32px)]">
        {children}
      </main>
    </>
  );
}
