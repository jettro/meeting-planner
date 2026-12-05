import { Typography } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { api, GUI_VERSION } from "../api/client";

/**
 * Which version is running, small and grey: `gui 1.0.0 · server 1.0.0 (2bff6eb)`.
 *
 * Both, because they are built apart (design_versioning.md R7): a planner left
 * open across a server upgrade shows the mismatch here. The server's is public,
 * so the login page has it too; while it is unknown the gui half still shows.
 */
export default function VersionFooter() {
  const server = useQuery({ queryKey: ["platform-version"], queryFn: api.platformVersion, staleTime: 60_000 });
  const running = server.data
    ? ` · server ${server.data.version}${server.data.commit ? ` (${server.data.commit})` : ""}`
    : "";
  const mismatch = server.data !== undefined && server.data.version !== GUI_VERSION;
  return (
    <Typography
      component="footer"
      variant="caption"
      color={mismatch ? "warning.main" : "text.disabled"}
      sx={{ display: "block", textAlign: "center", py: 2 }}
      title={server.data ? Object.entries(server.data.akgentic).map(([k, v]) => `${k} ${v}`).join("\n") : undefined}
    >
      gui {GUI_VERSION}
      {running}
    </Typography>
  );
}
