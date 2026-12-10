import { CommandPalette } from "@/components/shell/command-palette";
import { Frame } from "@/components/shell/frame";
import { NavPendingProvider } from "@/components/shell/nav-progress";
import { SIDEBAR_SCRIPT } from "@/components/shell/prefs";
import { ResetDialog } from "@/components/shell/reset-dialog";
import { StudioProviders } from "@/components/shell/studio-context";

/**
 * The studio shell. Static on purpose - no cookies() / headers() here - so every studio route can be prerendered and
 * the nav links prefetch complete routes in a production build: tab switches are instant.
 */
export default function StudioLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {/* applies the stored sidebar width before the shell paints (no expand-then-collapse on load) */}
      <script dangerouslySetInnerHTML={{ __html: SIDEBAR_SCRIPT }} />
      <StudioProviders>
        <NavPendingProvider>
          <Frame>{children}</Frame>
          <CommandPalette />
          <ResetDialog />
        </NavPendingProvider>
      </StudioProviders>
    </>
  );
}
