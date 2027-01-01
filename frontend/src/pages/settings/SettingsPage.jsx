// Ayarlar: solda bölümler, sağda seçili bölümün formu ve tablosu.
import Sections from "../../components/sections.jsx";
import { Appearance, Password } from "./account.jsx";
import Allowlist from "./Allowlist.jsx";
import { useNotice } from "./common.jsx";
import Databases from "./Databases.jsx";
import Environments from "./Environments.jsx";
import LoginOptions from "./LoginOptions.jsx";
import Machines from "./Machines.jsx";
import Teams from "./Teams.jsx";
import Users from "./Users.jsx";

const CONTENT = { environments: Environments, allowlist: Allowlist, teams: Teams, users: Users, databases: Databases, machines: Machines, login: LoginOptions, appearance: Appearance, password: Password };

export default function SettingsPage({ sections, current, ...props }) {
  const [notice, act] = useNotice();
  const Content = CONTENT[current];
  return (
    <Sections page="settings" title="Ayarlar" sections={sections} current={current}>
      {notice}
      <Content {...props} act={act} />
    </Sections>
  );
}
