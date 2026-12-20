import { client } from "@/client/client.gen"
import type { DocumentResponse } from "@/client/types.gen"

export interface DocumentDownloadUrlDescriptor {
  document_id: string
  download_url: string
  strategy: "presigned_get" | "proxy_stream"
  expires_in: number | null
  file_name: string
  mime_type: string
  file_size: number
}

export interface DocumentPresignUploadDescriptor {
  upload_id: string | null
  upload_strategy: "presigned_put" | "proxy_upload"
  upload_url: string
  method: "PUT" | "POST"
  headers: Record<string, string>
  expires_in: number
  file_name: string
  mime_type: string
  max_size_bytes: number
}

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

/**
 * Return true only for relative API paths or URLs matching the API/window origin.
 * Prevents attaching application Authorization Bearer tokens to external storage
 * presigned URLs (e.g., Backblaze B2, Cloudflare R2, AWS S3).
 */
export function isSameOriginApiUrl(url: string): boolean {
  const trimmed = url.trim()
  if (trimmed.startsWith("/")) {
    return !trimmed.startsWith("//")
  }
  try {
    const parsed = new URL(trimmed)
    const configuredBase = (client.getConfig().baseURL ?? "").trim()
    if (configuredBase) {
      try {
        const baseParsed = new URL(configuredBase)
        if (parsed.origin === baseParsed.origin) {
          return true
        }
      } catch {
        // Ignore malformed relative baseURL
      }
    }
    if (typeof window !== "undefined" && window.location?.origin) {
      return parsed.origin === window.location.origin
    }
    return false
  } catch {
    return false
  }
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

function triggerBrowserDownload(url: string, filename: string): void {
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  link.rel = "noopener noreferrer"
  document.body.appendChild(link)
  link.click()
  link.remove()
}

export async function downloadDocumentFile(
  doc: Pick<DocumentResponse, "id" | "file_name" | "title" | "access_url">,
): Promise<void> {
  const fallbackName = doc.file_name || doc.title || `document-${doc.id}`
  let targetUrl = normalizeDownloadUrl(doc)
  let strategy: "presigned_get" | "proxy_stream" = isSameOriginApiUrl(targetUrl)
    ? "proxy_stream"
    : "presigned_get"

  try {
    const descRes = await client.instance.get<DocumentDownloadUrlDescriptor>(
      `/api/v1/documents/${doc.id}/download-url`,
    )
    if (descRes.data?.download_url) {
      targetUrl = descRes.data.download_url
      strategy = descRes.data.strategy
    }
  } catch {
    // Backward compatibility fallback if server only exposes /download stream
  }

  // NEVER send Authorization headers or cookies to external presigned storage URLs.
  if (strategy === "presigned_get" || !isSameOriginApiUrl(targetUrl)) {
    try {
      const response = await fetch(targetUrl, {
        method: "GET",
        credentials: "omit",
      })
      if (!response.ok) {
        throw new Error(`Storage download failed (${response.status})`)
      }
      const headerDisposition =
        response.headers.get("content-disposition") ?? undefined
      const filename =
        parseFilenameFromHeader(headerDisposition) || fallbackName
      const blob = await response.blob()
      const blobUrl = URL.createObjectURL(blob)
      try {
        triggerBrowserDownload(blobUrl, filename)
      } finally {
        URL.revokeObjectURL(blobUrl)
      }
    } catch {
      triggerBrowserDownload(targetUrl, fallbackName)
    }
    return
  }

  const response = await client.instance.get<Blob>(targetUrl, {
    responseType: "blob",
  })

  const headerDisposition =
    (response.headers?.["content-disposition"] as string | undefined) ||
    (response.headers?.["Content-Disposition"] as string | undefined)
  const filename = parseFilenameFromHeader(headerDisposition) || fallbackName

  const blobUrl = URL.createObjectURL(response.data)
  try {
    triggerBrowserDownload(blobUrl, filename)
  } finally {
    URL.revokeObjectURL(blobUrl)
  }
}

/**
 * Upload a lesson document using direct presigned PUT (S3/Backblaze B2) when
 * enabled, falling back cleanly to authenticated multipart proxy upload on
 * local development storage. External PUT requests never send the app JWT.
 */
export async function uploadDocumentFile(
  lessonId: string,
  file: File,
  metadata: { title: string; description?: string; position?: number },
): Promise<DocumentResponse> {
  const presignRes =
    await client.instance.post<DocumentPresignUploadDescriptor>(
      `/api/v1/lessons/${lessonId}/documents/uploads/presign`,
      {
        file_name: file.name,
        content_type: file.type || "application/octet-stream",
        file_size: file.size,
      },
    )
  const presign = presignRes.data

  if (
    presign.upload_strategy === "presigned_put" &&
    presign.upload_id &&
    !isSameOriginApiUrl(presign.upload_url)
  ) {
    const putHeaders: Record<string, string> = {}
    for (const [k, v] of Object.entries(presign.headers || {})) {
      if (k.toLowerCase() !== "authorization") {
        putHeaders[k] = v
      }
    }
    const putRes = await fetch(presign.upload_url, {
      method: presign.method || "PUT",
      headers: putHeaders,
      body: file,
      credentials: "omit",
    })
    if (!putRes.ok) {
      throw new Error(`Direct storage upload failed (${putRes.status})`)
    }
    const completeRes = await client.instance.post<DocumentResponse>(
      `/api/v1/lessons/${lessonId}/documents/uploads/${encodeURIComponent(presign.upload_id)}/complete`,
      {
        title: metadata.title,
        description: metadata.description ?? null,
        position: metadata.position ?? null,
      },
    )
    return completeRes.data
  }

  const formData = new FormData()
  formData.append("file", file)
  formData.append("title", metadata.title)
  if (metadata.description) {
    formData.append("description", metadata.description)
  }
  const uploadRes = await client.instance.post<DocumentResponse>(
    `/api/v1/lessons/${lessonId}/documents/upload`,
    formData,
  )
  return uploadRes.data
}
