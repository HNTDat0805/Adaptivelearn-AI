import { client } from "@/client/client.gen"
import type { DocumentResponse } from "@/client/types.gen"

function normalizeDownloadUrl(
  doc: Pick<DocumentResponse, "id" | "access_url">,
): string {
  const rawUrl = doc.access_url?.trim()
  if (
    rawUrl &&
    (rawUrl.startsWith("/api/") ||
      rawUrl.startsWith("http://") ||
      rawUrl.startsWith("https://"))
  ) {
    return rawUrl
  }
  return `/api/v1/documents/${doc.id}/download`
}

function parseFilenameFromHeader(
  headerValue: string | undefined,
): string | null {
  if (!headerValue) return null
  const utf8Match = /filename\*=UTF-8''([^;\n]+)/i.exec(headerValue)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1])
    } catch {
      return utf8Match[1]
    }
  }
  const plainMatch = /filename="?([^";\n]+)"?/i.exec(headerValue)
  return plainMatch?.[1] ?? null
}

export async function downloadDocumentFile(
  doc: Pick<DocumentResponse, "id" | "file_name" | "title" | "access_url">,
): Promise<void> {
  const url = normalizeDownloadUrl(doc)
  const response = await client.instance.get<Blob>(url, {
    responseType: "blob",
  })

  const headerDisposition =
    (response.headers?.["content-disposition"] as string | undefined) ||
    (response.headers?.["Content-Disposition"] as string | undefined)
  const fallbackName = doc.file_name || doc.title || `document-${doc.id}`
  const filename = parseFilenameFromHeader(headerDisposition) || fallbackName

  const blobUrl = URL.createObjectURL(response.data)
  try {
    const link = document.createElement("a")
    link.href = blobUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
  } finally {
    URL.revokeObjectURL(blobUrl)
  }
}
