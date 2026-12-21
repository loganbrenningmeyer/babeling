const MIB = 1024 * 1024;
export const PROXY_FILE_LIMIT = 25 * MIB;
// Reserve space for multipart boundaries, metadata and headers.
export const PROXY_BODY_LIMIT = PROXY_FILE_LIMIT + MIB;

export function uploadSizeDetail(bytes: number) {
  return `${Math.ceil(bytes / MIB * 100) / 100} MiB > ${PROXY_FILE_LIMIT / MIB} MiB`;
}
