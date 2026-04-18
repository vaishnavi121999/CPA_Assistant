"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { documents, type Document, type ExtractedField } from "@/lib/api";

export default function DocumentReviewPage() {
  const params = useParams();
  const router = useRouter();
  const docId = params.id as string;
  const [document, setDocument] = useState<Document | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedField, setSelectedField] = useState<ExtractedField | null>(null);
  const [editingValue, setEditingValue] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractResult, setExtractResult] = useState<{ field_count: number } | null>(null);

  useEffect(() => {
    loadDocument();
  }, [docId]);

  const loadDocument = async () => {
    try {
      setLoading(true);
      const doc = await documents.get(docId);
      setDocument(doc);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    } finally {
      setLoading(false);
    }
  };

  const handleExtract = async () => {
    if (!document) return;
    setExtracting(true);
    setError(null);
    try {
      const result = await documents.extract(docId);
      setExtractResult(result);
      await loadDocument();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed");
    } finally {
      setExtracting(false);
    }
  };

  const handleFieldAction = async (
    field: ExtractedField,
    action: "accept" | "edit" | "reject"
  ) => {
    try {
      const value = action === "edit" ? editingValue : undefined;
      await documents.reviewField(docId, field.id, action, value);
      await loadDocument();
      setSelectedField(null);
      setEditingValue("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update field");
    }
  };

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case "block":
        return "bg-red-100 text-red-800 border-red-200";
      case "warn":
        return "bg-yellow-100 text-yellow-800 border-yellow-200";
      case "info":
        return "bg-blue-100 text-blue-800 border-blue-200";
      default:
        return "bg-gray-100 text-gray-800 border-gray-200";
    }
  };

  const getReviewStatusColor = (status: string) => {
    switch (status) {
      case "accepted":
        return "bg-green-100 text-green-800";
      case "edited":
        return "bg-orange-100 text-orange-800";
      case "rejected":
        return "bg-red-100 text-red-800";
      default:
        return "bg-gray-100 text-gray-800";
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 p-8">
        <div className="max-w-7xl mx-auto">
          <div className="text-center py-12">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
            <p className="mt-2 text-gray-600">Loading document...</p>
          </div>
        </div>
      </div>
    );
  }

  if (error || !document) {
    return (
      <div className="min-h-screen bg-gray-50 p-8">
        <div className="max-w-7xl mx-auto">
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded">
            {error || "Document not found"}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-6">
          <button
            onClick={() => router.push("/intake")}
            className="text-blue-600 hover:text-blue-800 mb-4 inline-block"
          >
            ← Back to Intake
          </button>
          <h1 className="text-3xl font-bold text-gray-900">
            Review: {document.form_kind.toUpperCase()} - Tax Year {document.tax_year}
          </h1>
          <p className="text-gray-600 mt-1">Document ID: {document.id}</p>
          <div className="flex items-center gap-3 mt-1">
            <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${
              document.status === "review_ready" ? "bg-green-100 text-green-800" :
              document.status === "extracting" ? "bg-blue-100 text-blue-800" :
              document.status === "failed" ? "bg-red-100 text-red-800" :
              "bg-yellow-100 text-yellow-800"
            }`}>
              {document.status}
            </span>
            {(document.status === "uploaded" || document.status === "failed") && (
              <button
                onClick={handleExtract}
                disabled={extracting}
                className="px-3 py-1 text-sm bg-indigo-600 text-white rounded hover:bg-indigo-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
              >
                {extracting ? "Extracting…" : "Run AI Extraction"}
              </button>
            )}
          </div>
          {extractResult && (
            <div className="mt-2 text-sm text-green-700 bg-green-50 border border-green-200 px-3 py-2 rounded">
              Extraction complete — {extractResult.field_count} fields extracted. Page refreshed.
            </div>
          )}
        </div>

        {document.flags.length > 0 && (
          <div className="mb-6 space-y-2">
            <h2 className="text-lg font-semibold text-gray-900">Flags</h2>
            {document.flags.map((flag) => (
              <div
                key={flag.id}
                className={`px-4 py-2 rounded border ${getSeverityColor(flag.severity)}`}
              >
                <span className="font-medium">{flag.reason}:</span> {flag.message}
              </div>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left: Extracted Fields */}
          <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-xl font-semibold text-gray-900 mb-4">Extracted Fields</h2>
            <div className="space-y-3">
              {document.fields.map((field) => (
                <div
                  key={field.id}
                  className={`p-4 border rounded-lg cursor-pointer transition-colors ${
                    selectedField?.id === field.id
                      ? "border-blue-500 bg-blue-50"
                      : "border-gray-200 hover:border-gray-300"
                  }`}
                  onClick={() => {
                    setSelectedField(field);
                    setEditingValue(field.edited_value_text || field.value_text);
                  }}
                >
                  <div className="flex justify-between items-start mb-2">
                    <span className="font-medium text-gray-900">{field.key}</span>
                    <span
                      className={`px-2 py-1 rounded text-xs ${getReviewStatusColor(
                        field.review_status
                      )}`}
                    >
                      {field.review_status}
                    </span>
                  </div>
                  <div className="text-sm text-gray-600 mb-1">
                    Value: {field.edited_value_text || field.value_text}
                  </div>
                  <div className="text-xs text-gray-500">
                    Confidence: {(field.confidence * 100).toFixed(1)}%
                    {field.source_page && ` | Page: ${field.source_page}`}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right: Field Actions / Source Region */}
          <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-xl font-semibold text-gray-900 mb-4">Field Review</h2>
            {selectedField ? (
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Field</label>
                  <p className="text-lg font-semibold">{selectedField.key}</p>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Extracted Value
                  </label>
                  <p className="text-gray-900">{selectedField.value_text}</p>
                </div>

                {selectedField.value_minor_units !== null && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Amount ({selectedField.currency})
                    </label>
                    <p className="text-gray-900">
                      ${(selectedField.value_minor_units / 100).toFixed(2)}
                    </p>
                  </div>
                )}

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Confidence</label>
                  <p className="text-gray-900">{(selectedField.confidence * 100).toFixed(1)}%</p>
                </div>

                {selectedField.source_bbox && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Source Region
                    </label>
                    <p className="text-sm text-gray-600">
                      Page {selectedField.source_page}: [{selectedField.source_bbox.join(", ")}]
                    </p>
                    <div className="mt-2 p-4 bg-gray-100 rounded border border-gray-300">
                      <p className="text-sm text-gray-500 text-center">
                        PDF viewer with highlighted region would render here
                      </p>
                      <p className="text-xs text-gray-400 text-center mt-1">
                        Bounding box: {selectedField.source_bbox.join(", ")}
                      </p>
                    </div>
                  </div>
                )}

                {selectedField.review_status === "pending" && (
                  <div className="pt-4 border-t">
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                      Edit Value (Optional)
                    </label>
                    <input
                      type="text"
                      value={editingValue}
                      onChange={(e) => setEditingValue(e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 mb-4"
                      placeholder="Enter corrected value"
                    />

                    <div className="flex gap-2">
                      <button
                        onClick={() => handleFieldAction(selectedField, "accept")}
                        className="flex-1 bg-green-600 text-white py-2 px-4 rounded-md hover:bg-green-700 transition-colors"
                      >
                        Accept
                      </button>
                      <button
                        onClick={() => handleFieldAction(selectedField, "edit")}
                        disabled={!editingValue}
                        className="flex-1 bg-orange-600 text-white py-2 px-4 rounded-md hover:bg-orange-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
                      >
                        Edit & Save
                      </button>
                      <button
                        onClick={() => handleFieldAction(selectedField, "reject")}
                        className="flex-1 bg-red-600 text-white py-2 px-4 rounded-md hover:bg-red-700 transition-colors"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}

                {selectedField.review_status !== "pending" && (
                  <div className="pt-4 border-t">
                    <p className="text-sm text-gray-600">
                      This field has been {selectedField.review_status}.
                    </p>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-center py-12 text-gray-500">
                Select a field from the left to review it
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
