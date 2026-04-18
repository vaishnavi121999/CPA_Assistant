"use client";

import { useEffect, useState } from "react";
import { api, documents, type Client, type UploadDocumentResponse } from "@/lib/api";

export default function IntakePage() {
  const [clients, setClients] = useState<Client[]>([]);
  const [clientId, setClientId] = useState("");
  const [taxYear, setTaxYear] = useState(new Date().getFullYear() - 1);
  const [formKind, setFormKind] = useState("w2");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<UploadDocumentResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Client[]>("/clients").then(setClients).catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) { setError("Please select a file"); return; }
    if (!clientId) { setError("Please select a client"); return; }

    setUploading(true);
    setError(null);
    setResult(null);

    try {
      const response = await documents.upload(clientId, taxYear, formKind, file);
      setResult(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Document Intake</h1>
        <p className="text-gray-500 mb-8">Upload a client document to start extraction and prefill review.</p>

        <form onSubmit={handleSubmit} className="bg-white shadow rounded-lg p-6 space-y-6">
          <div>
            <label htmlFor="client" className="block text-sm font-medium text-gray-700 mb-2">
              Client
            </label>
            <select
              id="client"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">— Select a client —</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.slug}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="tax_year" className="block text-sm font-medium text-gray-700 mb-2">
              Tax Year
            </label>
            <input
              type="number"
              id="tax_year"
              value={taxYear}
              onChange={(e) => setTaxYear(parseInt(e.target.value))}
              min={2020}
              max={new Date().getFullYear()}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label htmlFor="form_kind" className="block text-sm font-medium text-gray-700 mb-2">
              Form Kind
            </label>
            <select
              id="form_kind"
              value={formKind}
              onChange={(e) => setFormKind(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="w2">W-2</option>
              <option value="1099_nec">1099-NEC</option>
              <option value="1099_int">1099-INT</option>
              <option value="1099_div">1099-DIV</option>
              <option value="1099_b">1099-B</option>
              <option value="1099_r">1099-R</option>
              <option value="1098">1098</option>
              <option value="k1">K-1</option>
              <option value="statement">Bank/Brokerage Statement</option>
              <option value="unknown">Unknown</option>
            </select>
          </div>

          <div>
            <label htmlFor="file" className="block text-sm font-medium text-gray-700 mb-2">
              Document File (PDF)
            </label>
            <input
              type="file"
              id="file"
              accept=".pdf"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded">
              {error}
            </div>
          )}

          {result && (
            <div className="bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded">
              <p className="font-medium">Document uploaded successfully!</p>
              <p className="text-sm mt-1">Document ID: {result.id}</p>
              <p className="text-sm">Status: {result.status}</p>
              <a
                href={`/intake/${result.id}`}
                className="inline-block mt-2 text-green-700 underline hover:text-green-800"
              >
                Review extracted fields →
              </a>
            </div>
          )}

          <button
            type="submit"
            disabled={uploading || !file || !clientId}
            className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
          >
            {uploading ? "Uploading…" : "Upload Document"}
          </button>
        </form>
      </div>
    </div>
  );
}
