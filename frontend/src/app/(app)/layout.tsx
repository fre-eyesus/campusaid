import { Suspense } from "react";

import { AppFrame } from "./app-frame";

export default function AppLayout({ children }: LayoutProps<"/">) {
  // Signed-in pages depend on the URL and the session, so they render in the browser.
  return (
    <Suspense>
      <AppFrame>{children}</AppFrame>
    </Suspense>
  );
}
