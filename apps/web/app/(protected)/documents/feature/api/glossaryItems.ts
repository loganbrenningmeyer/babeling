import { timedFetch } from "../../../../../lib/timedFetch";
import {
  GlossaryItemSaveRequest,
  GlossaryItemSaveRequestDTO,
  GlossaryItemSaveResponse,
  GlossaryItemSaveResponseDTO,
  toGlossaryItemSaveRequestDTO,
  GlossaryItemLoadResponse,
  GlossaryItemLoadResponseDTO,
  GlossaryItemsLoadResponse,
  GlossaryItemsLoadResponseDTO,
  GlossaryItemDeleteResponse,
  GlossaryItemDeleteResponseDTO,
  fromGlossaryItemSaveResponseDTO,
  fromGlossaryItemLoadResponseDTO,
  fromGlossaryItemDeleteResponseDTO,
  fromGlossaryItemsLoadResponseDTO,
} from "../types/glossaryItem";


/**************************
 * `saveGlossaryItem()`
 * -- POST: /api/glossary_items
 * -- Saves annotation information to database as glossary_item
 **************************/
export async function saveGlossaryItem(args: GlossaryItemSaveRequest): Promise<GlossaryItemSaveResponse> {
  const body: GlossaryItemSaveRequestDTO = toGlossaryItemSaveRequestDTO(args);

  const res = await timedFetch("/api/glossary_items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error("Failed to save glossary item");
  }

  const data = (await res.json()) as GlossaryItemSaveResponseDTO;
  if (!Number.isSafeInteger(data?.glossary_item_id)) throw new Error("Bookmark not confirmed");
  return fromGlossaryItemSaveResponseDTO(data);
}


/**************************
 * `loadGlossaryItem()`
 * -- GET: /api/glossary_items/[glossary_item_id]
 * -- Load glossary_item data from database
 **************************/
export async function loadGlossaryItem(glossary_item_id: number): Promise<GlossaryItemLoadResponse> {
  const res = await timedFetch(`/api/glossary_items/${glossary_item_id}`, {
    method: "GET",
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error("Failed to load glossary item");
  }

  const data = (await res.json()) as GlossaryItemLoadResponseDTO;
  return fromGlossaryItemLoadResponseDTO(data);
}


/**************************
 * `loadGlossaryItems()`
 * -- Gets all glossary items from user's library
 **************************/
// Page practice uses the same glossary list to filter out saved word occurrences.
export async function loadGlossaryItems(): Promise<GlossaryItemsLoadResponse> {
  const res = await timedFetch("/api/glossary_items", {
    method: "GET",
    cache: "no-store",
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error("Failed to load recent documents");
  }

  const { glossaryItems } = fromGlossaryItemsLoadResponseDTO(
    data as GlossaryItemsLoadResponseDTO
  );

  return { glossaryItems };
}


/**************************
 * `deleteGlossaryItem()`
 * -- DELETE: /api/glossary_items/[glossary_item_id]
 * -- Delete glossary_item data from database by ID
 **************************/
export async function deleteGlossaryItem(glossary_item_id: number): Promise<GlossaryItemDeleteResponse> {
  const res = await timedFetch(`/api/glossary_items/${glossary_item_id}`, {
    method: "DELETE",
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error("Failed to delete glossary item");
  }

  const data = (await res.json()) as GlossaryItemDeleteResponseDTO;
  if (!data?.ok || data.glossary_item_id !== glossary_item_id) throw new Error("Deletion not confirmed");
  return fromGlossaryItemDeleteResponseDTO(data);
}
