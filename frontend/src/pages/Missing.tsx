import { Link } from "react-router-dom";
import { Empty } from "../ui/bits";

export default function Missing() {
  return <div className="wrap"><Empty title="This page isn't on the menu">The address may be mistyped. <Link className="link" to="/">Go to the home page</Link></Empty></div>;
}
