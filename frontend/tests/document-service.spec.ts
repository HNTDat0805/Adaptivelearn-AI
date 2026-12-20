import { expect, test } from "@playwright/test"
import { client } from "../src/client/client.gen"
import {
  downloadDocumentFile,
  isSameOriginApiUrl,
  uploadDocumentFile,
} from "../src/services/documentService"

test.describe("documentService presigned URL & JWT leakage protection", () => {
  test("isSameOriginApiUrl distinguishes internal API paths from external S3/B2 URLs", () => {
    expect(isSameOriginApiUrl("/api/v1/documents/123/download")).toBe(true)
    expect(isSameOriginApiUrl("//s3.us-west-004.backblazeb2.com/x")).toBe(false)
    expect(
      isSameOriginApiUrl(
        "https://s3.us-west-004.backblazeb2.com/bucket/courses/a.pdf?X-Amz-Signature=abc",
      ),
    ).toBe(false)
  })

  test("presigned GET download never sends Authorization header", async () => {
    const origGet = client.instance.get
    const origFetch = globalThis.fetch
    let fetchHeaders: HeadersInit | undefined
    let fetchCredentials: RequestCredentials | undefined
    let axiosBlobCalled = false

    client.instance.get = (async (url: string, config?: unknown) => {
      if (url.endsWith("/download-url")) {
        return {
          data: {
            document_id: "doc-1",
            download_url:
              "https://s3.us-west-004.backblazeb2.com/bucket/doc.pdf?X-Amz-Signature=xyz",
            strategy: "presigned_get",
            expires_in: 300,
            file_name: "doc.pdf",
            mime_type: "application/pdf",
            file_size: 42,
          },
        }
      }
      axiosBlobCalled = Boolean(config)
      throw new Error("Should not use axios for external presigned GET")
    }) as typeof client.instance.get

    globalThis.fetch = (async (
      _input: RequestInfo | URL,
      init?: RequestInit,
    ) => {
      fetchHeaders = init?.headers
      fetchCredentials = init?.credentials
      return new Response(new Blob(["pdf"], { type: "application/pdf" }), {
        status: 200,
        headers: {
          "content-disposition": 'attachment; filename="doc.pdf"',
        },
      })
    }) as typeof globalThis.fetch

    try {
      // In Node unit test env document isn't defined; triggerDownload fallback may throw
      // after fetch completes, so inspect fetch invocation safely.
      await downloadDocumentFile({
        id: "doc-1",
        file_name: "doc.pdf",
        title: "Lecture 1",
        access_url: null,
      }).catch(() => undefined)

      expect(axiosBlobCalled).toBe(false)
      expect(fetchCredentials).toBe("omit")
      expect(fetchHeaders).toBeUndefined()
    } finally {
      client.instance.get = origGet
      globalThis.fetch = origFetch
    }
  })

  test("presigned PUT upload strips Authorization header and calls complete", async () => {
    const origPost = client.instance.post
    const origFetch = globalThis.fetch
    let putHeaders: Record<string, string> | undefined
    let putCredentials: RequestCredentials | undefined
    const postedUrls: string[] = []

    client.instance.post = (async (url: string) => {
      postedUrls.push(url)
      if (url.endsWith("/uploads/presign")) {
        return {
          data: {
            upload_id: "0123456789abcdef0123456789abcdef",
            upload_strategy: "presigned_put",
            upload_url:
              "https://s3.us-west-004.backblazeb2.com/bucket/server-key.pdf?X-Amz-Signature=sig",
            method: "PUT",
            headers: {
              "Content-Type": "application/pdf",
              Authorization: "Bearer must-be-stripped",
            },
            expires_in: 900,
            file_name: "notes.pdf",
            mime_type: "application/pdf",
            max_size_bytes: 52428800,
          },
        }
      }
      return {
        data: {
          id: "doc-new",
          file_name: "notes.pdf",
        },
      }
    }) as typeof client.instance.post

    globalThis.fetch = (async (
      _input: RequestInfo | URL,
      init?: RequestInit,
    ) => {
      putHeaders = init?.headers as Record<string, string>
      putCredentials = init?.credentials
      return new Response("", { status: 200 })
    }) as typeof globalThis.fetch

    try {
      const file = new File(["hello"], "notes.pdf", {
        type: "application/pdf",
      })
      const created = await uploadDocumentFile("lesson-1", file, {
        title: "Notes",
      })
      expect(created.id).toBe("doc-new")
      expect(putCredentials).toBe("omit")
      expect(putHeaders?.Authorization).toBeUndefined()
      expect(putHeaders?.["Content-Type"]).toBe("application/pdf")
      expect(postedUrls).toEqual([
        "/api/v1/lessons/lesson-1/documents/uploads/presign",
        "/api/v1/lessons/lesson-1/documents/uploads/0123456789abcdef0123456789abcdef/complete",
      ])
    } finally {
      client.instance.post = origPost
      globalThis.fetch = origFetch
    }
  })
})
