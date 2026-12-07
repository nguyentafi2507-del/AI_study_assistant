import toast from "react-hot-toast";
import api from "@/lib/api";

export type ExportFormat = "pdf" | "docx" | "xlsx" | "csv" | "apkg";

function extractFilename(disposition: string | undefined, fallback: string): string {
  if (!disposition) return fallback;
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      // fallback below
    }
  }
  const plainMatch = disposition.match(/filename="?([^";]+)"?/i);
  if (plainMatch?.[1]) return plainMatch[1].trim();
  return fallback;
}

/** Tải blob file từ backend (kèm JWT) để xem trước PDF hoặc tải xuống. */
export async function fetchExportBlobUrl(
  endpoint: string,
  fallbackName = "export.pdf"
): Promise<{ blobUrl: string; filename: string }> {
  const res = await api.get(endpoint, { responseType: "blob", timeout: 60000 });
  const filename = extractFilename(res.headers["content-disposition"], fallbackName);
  const contentType =
    typeof res.headers["content-type"] === "string" ? res.headers["content-type"] : "application/pdf";
  const blob = new Blob([res.data], { type: contentType });
  return { blobUrl: window.URL.createObjectURL(blob), filename };
}

/** Tải file xuất từ backend (có kèm JWT qua axios interceptor). */
export async function downloadExportFile(endpoint: string, fallbackName = "export"): Promise<void> {
  try {
    const { blobUrl, filename } = await fetchExportBlobUrl(endpoint, fallbackName);
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(blobUrl);

    toast.success(`Đã tải xuống ${filename}`);
  } catch (err: any) {
    toast.error(err?.response?.data?.detail || "Xuất file thất bại, thử lại sau.");
  }
}
