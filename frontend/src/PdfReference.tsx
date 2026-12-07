import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  GripVertical,
} from "lucide-react";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.mjs?url";
import { version as pdfVersion } from "pdfjs-dist/package.json";
import { api } from "./api";

function remembered(url: string): {
  page: number;
  zoom: string;
  ratio: number;
} {
  try {
    const saved = JSON.parse(
      sessionStorage.getItem("exatest-pdf:" + url) || "{}",
    );
    return {
      page: Number.isInteger(saved.page) && saved.page > 0 ? saved.page : 1,
      zoom: ["fit", "1", "1.5", "2"].includes(saved.zoom) ? saved.zoom : "fit",
      ratio: Number.isFinite(saved.ratio)
        ? Math.max(25, Math.min(75, saved.ratio))
        : 50,
    };
  } catch {
    return { page: 1, zoom: "fit", ratio: 50 };
  }
}

export function PdfViewer({ url }: { url: string }) {
  const saved = useRef(remembered(url)),
    [page, setPage] = useState(saved.current.page),
    [zoom, setZoom] = useState(saved.current.zoom),
    [pages, setPages] = useState(0),
    [loading, setLoading] = useState(true),
    [fallback, setFallback] = useState(false),
    [error, setError] = useState(""),
    [pageText, setPageText] = useState("");
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null),
    [width, setWidth] = useState(500),
    [previewPages, setPreviewPages] = useState(0),
    [previewState, setPreviewState] = useState("pending"),
    [retry, setRetry] = useState(0);
  const canvas = useRef<HTMLCanvasElement>(null),
    host = useRef<HTMLDivElement>(null),
    render = useRef<RenderTask | null>(null);
  const path = url.replace(/^\/api\/v1/, "");
  useEffect(() => {
    try {
      sessionStorage.setItem(
        "exatest-pdf:" + url,
        JSON.stringify({ ...remembered(url), page, zoom }),
      );
    } catch {
      /* Reading works without storage. */
    }
  }, [url, page, zoom]);
  useEffect(() => {
    const resize = () =>
      setWidth(Math.max(180, host.current?.clientWidth || 500));
    resize();
    const observer =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
    if (host.current) observer?.observe(host.current);
    window.addEventListener("resize", resize);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", resize);
    };
  }, []);
  useEffect(() => {
    let active = true,
      task: { destroy: () => Promise<void> } | undefined;
    setLoading(true);
    setError("");
    setFallback(false);
    setPdf(null);
    import("pdfjs-dist/legacy/build/pdf.mjs")
      .then(async (pdfjs) => {
        pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
        const loading = pdfjs.getDocument({
          url,
          withCredentials: true,
          cMapUrl: `/assets/pdf-${pdfVersion}/cmaps/`,
          cMapPacked: true,
          standardFontDataUrl: `/assets/pdf-${pdfVersion}/standard_fonts/`,
          useWasm: false,
          isOffscreenCanvasSupported: false,
          disableFontFace: true,
          enableXfa: false,
          disableAutoFetch: true,
          disableStream: true,
        });
        task = loading;
        const document = await loading.promise;
        if (!active) {
          await loading.destroy();
          return;
        }
        setPages(document.numPages);
        setPage((p) => Math.min(p, document.numPages));
        setPdf(document);
      })
      .catch(() => {
        if (active) {
          setFallback(true);
          setLoading(false);
        }
      });
    return () => {
      active = false;
      render.current?.cancel();
      void task?.destroy();
    };
  }, [url, retry]);
  useEffect(() => {
    if (!pdf || fallback) return;
    let active = true;
    setLoading(true);
    setError("");
    (async () => {
      const source = await pdf.getPage(page);
      if (!active || !canvas.current) return;
      const natural = source.getViewport({ scale: 1 }),
        scale =
          zoom === "fit"
            ? Math.max(0.1, (width - 24) / natural.width)
            : Number(zoom),
        density = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = source.getViewport({ scale: scale * density });
      render.current?.cancel();
      canvas.current.width = Math.ceil(viewport.width);
      canvas.current.height = Math.ceil(viewport.height);
      canvas.current.style.width = `${viewport.width / density}px`;
      canvas.current.style.height = `${viewport.height / density}px`;
      const context = canvas.current.getContext("2d");
      if (!context) throw new Error("Canvas unavailable");
      const task = source.render({
        canvas: canvas.current,
        canvasContext: context,
        viewport,
      });
      render.current = task;
      await task.promise;
      const text = await source.getTextContent();
      if (active) {
        setPageText(
          text.items.map((item) => ("str" in item ? item.str : "")).join(" "),
        );
        setLoading(false);
      }
    })().catch((error) => {
      if (active && error?.name !== "RenderingCancelledException") {
        setFallback(true);
        setLoading(false);
      }
    });
    return () => {
      active = false;
      render.current?.cancel();
    };
  }, [pdf, fallback, page, zoom, width]);
  useEffect(() => {
    if (!fallback) return;
    let active = true,
      timer: ReturnType<typeof setTimeout> | undefined,
      delay = 3000;
    const update = async () => {
      if (document.hidden || !navigator.onLine) {
        timer = setTimeout(update, 15000);
        return;
      }
      try {
        const info = await api<{
          pages: number;
          preview_pages: number;
          preview_state: string;
          preview_error: string;
        }>(path + "/info");
        if (!active) return;
        setPages(info.pages);
        setPage((p) => Math.min(p, info.pages));
        setPreviewPages(info.preview_pages);
        setPreviewState(info.preview_state);
        setError(info.preview_error || "");
        if (info.preview_pages >= page) {
          const data = await api<{ text: string }>(
            path + `/pages/${page}?text=1`,
          );
          if (active) setPageText(data.text);
        } else if (info.preview_state !== "failed") {
          timer = setTimeout(update, delay);
          delay = Math.min(20000, delay * 1.5);
        }
      } catch (error) {
        if (active)
          setError(
            error instanceof Error
              ? error.message
              : "The PDF preview is unavailable.",
          );
      }
    };
    void update();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [fallback, path, page, retry]);
  return (
    <section className="pdf-viewer" aria-label="Essay reference PDF">
      <div className="pdf-toolbar">
        <FileText size={17} />
        <strong>Reference</strong>
        <button
          type="button"
          className="icon"
          aria-label="Previous PDF page"
          disabled={page <= 1}
          onClick={() => setPage((p) => p - 1)}
        >
          <ChevronLeft size={17} />
        </button>
        <label className="pdf-page-input">
          <span className="sr-only">PDF page</span>
          <input
            type="number"
            min={1}
            max={pages || 1}
            value={page}
            onChange={(e) => {
              const n = Number(e.target.value);
              if (Number.isInteger(n) && n >= 1 && n <= pages) setPage(n);
            }}
          />
        </label>
        <span>/ {pages || "…"}</span>
        <button
          type="button"
          className="icon"
          aria-label="Next PDF page"
          disabled={!pages || page >= pages}
          onClick={() => setPage((p) => p + 1)}
        >
          <ChevronRight size={17} />
        </button>
        <label>
          <span className="sr-only">PDF zoom</span>
          <select value={zoom} onChange={(e) => setZoom(e.target.value)}>
            <option value="fit">Fit width</option>
            <option value="1">100%</option>
            <option value="1.5">150%</option>
            <option value="2">200%</option>
          </select>
        </label>
      </div>
      <div className="pdf-page-viewport" ref={host}>
        {!fallback ? (
          <>
            <canvas ref={canvas} aria-label={`Reference PDF page ${page}`} />
            {loading && <p role="status">Loading reference…</p>}
          </>
        ) : previewPages >= page ? (
          <img
            src={url + `/pages/${page}`}
            alt={`Reference PDF page ${page}`}
            style={{
              width: zoom === "fit" ? "100%" : `${Number(zoom) * 100}%`,
              maxWidth: "none",
            }}
          />
        ) : (
          <div role="status">
            <p>
              {previewState === "failed"
                ? "The compatible PDF preview is unavailable."
                : "Preparing a compatible page preview…"}
            </p>
            <button type="button" onClick={() => setRetry((n) => n + 1)}>
              Retry preview
            </button>
          </div>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
      {pageText && (
        <details className="pdf-page-text">
          <summary>Read this page as text</summary>
          <p>{pageText}</p>
        </details>
      )}
    </section>
  );
}

export function EssayPdfSplit({
  url,
  children,
}: {
  url: string;
  children: ReactNode;
}) {
  const [ratio, setRatio] = useState(() => remembered(url).ratio),
    host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    try {
      sessionStorage.setItem(
        "exatest-pdf:" + url,
        JSON.stringify({ ...remembered(url), ratio }),
      );
    } catch {
      /* Optional convenience. */
    }
  }, [url, ratio]);
  return (
    <div
      ref={host}
      className="essay-pdf-split"
      style={{
        gridTemplateColumns: `minmax(0,${ratio}fr) 12px minmax(0,${100 - ratio}fr)`,
      }}
    >
      <PdfViewer key={url} url={url} />
      <div
        className="essay-pdf-divider"
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize reference and essay panels"
        aria-valuemin={25}
        aria-valuemax={75}
        aria-valuenow={Math.round(ratio)}
        tabIndex={0}
        onKeyDown={(e) => {
          if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
            e.preventDefault();
            setRatio((n) =>
              Math.max(25, Math.min(75, n + (e.key === "ArrowLeft" ? -5 : 5))),
            );
          }
        }}
        onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
        onPointerMove={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId) || !host.current)
            return;
          const box = host.current.getBoundingClientRect();
          setRatio(
            Math.max(
              25,
              Math.min(75, ((e.clientX - box.left) / box.width) * 100),
            ),
          );
        }}
        onPointerUp={(e) => e.currentTarget.releasePointerCapture(e.pointerId)}
      >
        <GripVertical size={14} />
      </div>
      <div className="essay-pdf-writing">{children}</div>
    </div>
  );
}
