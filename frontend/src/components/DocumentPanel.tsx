import { useEffect, useRef, useState } from "react";
import { FileText, LoaderCircle, TriangleAlert, Upload } from "lucide-react";

import { api } from "../api/client";
import type { ProjectDocument } from "../types";
import DocumentSearch from "./DocumentSearch";

type Props = {
  projectId: number;
  defaultRole: string;
  readOnly?: boolean;
  onUploaded?: () => void;
};

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function DocumentPanel({ projectId, defaultRole, readOnly = false, onUploaded }: Props) {
  const [documents, setDocuments] = useState<ProjectDocument[] | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listDocuments(projectId)
      .then((docs) => {
        if (!cancelled) setDocuments(docs);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load documents.");
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  async function upload(file: File) {
    setUploading(true);
    setError("");
    try {
      await api.uploadDocument(projectId, file, defaultRole);
      setDocuments(await api.listDocuments(projectId));
      onUploaded?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div className="cf-documents">
      <p className="cf-muted-note">
        Documents stay on this computer. PDF and DOCX up to 50 MB. Scanned PDFs are accepted but flagged for OCR.
      </p>

      {!readOnly && (
        <label className={`cf-dropzone ${uploading ? "busy" : ""}`}>
          {uploading ? <LoaderCircle className="cf-spinner" size={20} /> : <Upload size={20} />}
          <span>{uploading ? "Uploading and extracting text…" : "Choose a PDF or DOCX file"}</span>
          <input
            ref={input}
            type="file"
            accept=".pdf,.docx"
            disabled={uploading}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload(file);
            }}
          />
        </label>
      )}

      {error && <div className="cf-stage-error">{error}</div>}

      {documents === null ? (
        <div className="cf-stage-loading"><LoaderCircle className="cf-spinner" size={20} /></div>
      ) : documents.length === 0 ? (
        <p className="cf-muted-note">No documents uploaded yet.</p>
      ) : (
        <ul className="cf-document-list">
          {documents.map((doc) => (
            <li key={doc.document_id}>
              <FileText size={18} />
              <div>
                <strong>{doc.original_filename}</strong>
                <small>
                  {doc.format.toUpperCase()} · {formatSize(doc.size_bytes)}
                  {doc.page_count ? ` · ${doc.page_count} pages` : ""} · {new Date(doc.uploaded_at).toLocaleString()}
                </small>
              </div>
              {doc.status === "extracted" ? (
                <span className="cf-brief-pill complete">Text extracted</span>
              ) : (
                <span className="cf-brief-pill pending" title={doc.message}>
                  <TriangleAlert size={12} /> OCR required
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {documents !== null && documents.length > 0 && <DocumentSearch projectId={projectId} />}
    </div>
  );
}
