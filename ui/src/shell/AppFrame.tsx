import { Grid, Layout, Typography } from "antd";
import { Link, Outlet } from "react-router";
import { AskButton } from "../modules/chat";
import { WhoAmI } from "../modules/people";
import { TourButton, TourProvider } from "../modules/tour";

/** The app's frame: a header and the page. The app's real name is still to be chosen (HANDOFF §2). */
export function AppFrame() {
  const pad = Grid.useBreakpoint().md === false ? 12 : 24;
  return (
    <TourProvider>
      <Layout style={{ minHeight: "100vh" }}>
        <Layout.Header
          style={{
            paddingInline: pad,
            display: "flex",
            alignItems: "center",
            gap: 24,
            background: "#fff",
            borderBottom: "1px solid #f0f0f0",
          }}
        >
          <Link to="/">
            <Typography.Title level={4} style={{ margin: 0 }}>
              Potency reports
            </Typography.Title>
          </Link>
          <Link to="/studies">Studies</Link>
          <Link to="/crawl-queries">Knowledge bases</Link>
          <a href="/Bookshelf">Bookshelf</a>
          <span style={{ flex: 1 }} />
          <AskButton />
          <WhoAmI />
          <Link to="/admin">Admin</Link>
          <Link to="/how">How it works</Link>
          <TourButton />
        </Layout.Header>
        <Layout.Content style={{ padding: pad }}>
          <Outlet />
        </Layout.Content>
      </Layout>
    </TourProvider>
  );
}
