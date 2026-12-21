import { handleRoute } from "@/lib/route-errors";
import { forwardUpload } from "../forwardUpload";

function postHandler(req: Request) {
  return forwardUpload(req, "pdf-preview");
}

export const POST = handleRoute(postHandler);
