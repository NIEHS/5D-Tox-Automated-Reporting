import { Grid, Layout, Typography } from "antd";
import { Link, Outlet } from "react-router";
import { AskButton } from "../modules/chat";
import { NoRole, usePeople, WhoAmI } from "../modules/people";
import { TourButton, TourProvider } from "../modules/tour";

/** The app's frame: a header and the page. The app's real name is still to be chosen (HANDOFF §2). */
export function AppFrame() {
  const pad = Grid.useBreakpoint().md === false ? 12 : 24;
  // once the roles are in force, a name with no role (and no name) sees nothing: asked again every
  // half minute while that lasts, so the pages come up when a role is given
  const people = usePeople();
  const reading = people.data?.reading;
  const shut = reading && !reading.allowed ? reading : null;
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
          {!shut && <AskButton />}
          <WhoAmI />
          <Link to="/admin">Admin</Link>
          <Link to="/how">How it works</Link>
          <TourButton />
        </Layout.Header>
        <Layout.Content style={{ padding: pad }}>
          {shut ? <NoRole reading={shut} /> : <Outlet />}
        </Layout.Content>
      </Layout>
    </TourProvider>
  );
}
