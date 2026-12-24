import { Link } from "react-router-dom";
import { strings } from "../strings";

export default function NotFoundPage() {
  return (
    <div>
      <h1>{strings.notFound.title}</h1>
      <p>{strings.notFound.body}</p>
      <Link to="/">{strings.notFound.back}</Link>
    </div>
  );
}
