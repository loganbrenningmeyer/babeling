import { handleRoute } from "@/lib/route-errors";
import { forwardUpload } from "../forwardUpload";

function postHandler(req: Request) {
  return forwardUpload(req, "browse");
}

export const POST = handleRoute(postHandler);
