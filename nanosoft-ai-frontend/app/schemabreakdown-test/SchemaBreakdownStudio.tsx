'use client';

import React, { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import BackgroundLayer from '../components/BackgroundLayer';
import { useTheme } from '../components/useTheme';
import {
  IconUpload,
  IconDatabase,
  IconBrain,
  IconCheck,
  IconFileSpreadsheet,
  IconTable,
  IconCode,
  IconSparkles,
  IconRefresh,
  IconSearch,
  IconPlus,
  IconX,
  IconArrowLeft,
  IconAlertCircle,
  IconPlayerPlay,
  IconChevronRight,
} from '@tabler/icons-react';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL 
  ? `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/schemabreakdown`
  : 'http://127.0.0.1:8001/api/schemabreakdown';

const GRAPHQL_ENDPOINT = process.env.NEXT_PUBLIC_API_BASE_URL
  ? `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/schemabreakdown/graphql`
  : 'http://127.0.0.1:8001/api/schemabreakdown/graphql';

interface EditableField {
  source_name: string;
  source_path: string;
  canonical_name: string;
  data_type: string;
  semantic_type: string;
  description: string;
  is_mandatory: boolean;
  mandatory_reason: string;
  enums: string[];
}

export default function SchemaBreakdownStudio() {
  const router = useRouter();
  const { theme } = useTheme();

  // Workflow Step: 1 = Upload, 2 = Semantic Review & Edit, 3 = Ingested & Query
  const [currentStep, setCurrentStep] = useState<number>(1);

  // Source Config
  const [userId, setUserId] = useState<string>('590');
  const [sourceName, setSourceName] = useState<string>('');
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState<boolean>(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Active Source
  const [sourceId, setSourceId] = useState<number | null>(null);
  const [sourceStatus, setSourceStatus] = useState<string>('pending');
  const [discovery, setDiscovery] = useState<any>(null);

  // Human-Editable Semantic State
  const [editableFields, setEditableFields] = useState<EditableField[]>([]);
  const [newEnumInputs, setNewEnumInputs] = useState<Record<string, string>>({});

  // Loading States for each specific card/action
  const [loadingDiscovery, setLoadingDiscovery] = useState<boolean>(false);
  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(false);
  const [loadingConfirm, setLoadingConfirm] = useState<boolean>(false);
  const [loadingIngest, setLoadingIngest] = useState<boolean>(false);

  // Ingested records & GraphQL
  const [ingestionSummary, setIngestionSummary] = useState<any>(null);
  const [records, setRecords] = useState<any[]>([]);
  const [recordsCount, setRecordsCount] = useState<number>(0);
  const [recordsSearch, setRecordsSearch] = useState<string>('');
  const [graphqlOpen, setGraphqlOpen] = useState<boolean>(false);
  const [graphqlQuery, setGraphqlQuery] = useState<string>('');
  const [graphqlResult, setGraphqlResult] = useState<string | null>(null);
  const [graphqlLoading, setGraphqlLoading] = useState<boolean>(false);

  // Global Error Banner
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Available dropdown options
  const DATA_TYPES = ['string', 'integer', 'float', 'boolean', 'date', 'timestamp'];
  const SEMANTIC_TYPES = [
    'identifier',
    'name',
    'status',
    'category',
    'currency',
    'quantity',
    'date',
    'timestamp',
    'email',
    'phone',
    'address',
    'flag',
    'other',
  ];

  // Helper demo CSV
  const loadDemoCSV = () => {
    const csvContent = `AssetTag,Name,Category,Status,LocationId,PurchasePrice,InstallationDate
AST-1001,Main Chiller Unit 1,HVAC,Active,LOC-A1,54000.00,2021-04-12
AST-1002,Emergency Diesel Generator,Power,Active,LOC-B2,89000.00,2020-11-05
AST-1003,Hydraulic Elevator Cabin 3,Mobility,Under_Maintenance,LOC-A1,32000.00,2022-01-20
AST-1004,Water Filtration Pump,Plumbing,Active,LOC-C4,12500.00,2023-06-15
AST-1005,Fire Alarm Central Panel,Safety,Active,LOC-A1,18000.00,2019-08-30
AST-1006,Secondary Air Handler,HVAC,Decommissioned,LOC-B2,27500.00,2018-02-10
AST-1007,Rooftop Solar Array Inverter,Power,Active,LOC-ROOF,41000.00,2022-09-18`;

    const blob = new Blob([csvContent], { type: 'text/csv' });
    const demoFile = new File([blob], 'facility_assets_sample.csv', { type: 'text/csv' });
    setFile(demoFile);
    setSourceName('Facility Assets');
    setErrorBanner(null);
  };

  // Step 1: Upload & Discover
  const handleUploadAndDiscover = async () => {
    if (!file) {
      setErrorBanner('Please select or drop a CSV/Excel file first.');
      return;
    }

    setLoadingDiscovery(true);
    setErrorBanner(null);

    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('user_id', userId);
      if (sourceName.trim()) {
        formData.append('name', sourceName.trim());
      }

      const res = await fetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Upload failed');

      setSourceId(data.source.id);
      setSourceStatus(data.source.status || 'structure_confirmed');
      setDiscovery(data.discovery);
      setCurrentStep(2);

      // Auto-trigger semantic agent for smooth, seamless UX
      runSemanticAnalysis(data.source.id, data.discovery);
    } catch (err: any) {
      setErrorBanner(err.message);
    } finally {
      setLoadingDiscovery(false);
    }
  };

  // Step 2: Semantic Analysis
  const runSemanticAnalysis = async (sId?: number, disc?: any) => {
    const targetSourceId = sId || sourceId;
    if (!targetSourceId) return;

    setLoadingAnalysis(true);
    setErrorBanner(null);

    try {
      const res = await fetch(`${API_BASE}/${targetSourceId}/analyze`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Semantic Analysis failed');

      const analysis = data.analysis;
      setSourceStatus('understood');

      // Populate Editable Fields
      const discFields = (disc || discovery)?.modules?.[0]?.fields || [];
      const fieldsFromAI = analysis.fields || [];

      const initialFields: EditableField[] = fieldsFromAI.map((f: any) => {
        const isMandatory = (analysis.mandatory_fields || []).some(
          (mf: any) => mf.field_name === f.source_name || mf.field_name === f.canonical_name
        );
        const mReason = (analysis.mandatory_fields || []).find(
          (mf: any) => mf.field_name === f.source_name || mf.field_name === f.canonical_name
        )?.reason;

        const fieldEnums = (analysis.enums || [])
          .filter((e: any) => e.field_name === f.source_name || e.field_name === f.canonical_name)
          .map((e: any) => String(e.value));

        return {
          source_name: f.source_name,
          source_path: f.source_path || f.source_name,
          canonical_name: f.canonical_name || f.source_name.toLowerCase().replace(/[^a-z0-9]/g, '_'),
          data_type: f.data_type || 'string',
          semantic_type: f.semantic_type || 'other',
          description: f.description || '',
          is_mandatory: isMandatory,
          mandatory_reason: mReason || '',
          enums: fieldEnums,
        };
      });

      // Fallback: If AI returned 0 fields, initialize from discovery
      if (initialFields.length === 0 && discFields.length > 0) {
        discFields.forEach((df: any) => {
          initialFields.push({
            source_name: df.name,
            source_path: df.name,
            canonical_name: df.name.toLowerCase().replace(/[^a-z0-9]/g, '_'),
            data_type: df.data_type || 'string',
            semantic_type: 'other',
            description: '',
            is_mandatory: !df.nullable,
            mandatory_reason: '',
            enums: [],
          });
        });
      }

      setEditableFields(initialFields);
      setCurrentStep(2);
    } catch (err: any) {
      setErrorBanner(`AI Analysis Error: ${err.message}`);
    } finally {
      setLoadingAnalysis(false);
    }
  };

  // Human Edit Handlers
  const handleFieldChange = (index: number, key: keyof EditableField, value: any) => {
    setEditableFields((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [key]: value };
      return updated;
    });
  };

  const handleAddEnum = (fieldIndex: number, sourceName: string) => {
    const val = (newEnumInputs[sourceName] || '').trim();
    if (!val) return;

    setEditableFields((prev) => {
      const updated = [...prev];
      if (!updated[fieldIndex].enums.includes(val)) {
        updated[fieldIndex] = {
          ...updated[fieldIndex],
          enums: [...updated[fieldIndex].enums, val],
        };
      }
      return updated;
    });

    setNewEnumInputs((prev) => ({ ...prev, [sourceName]: '' }));
  };

  const handleRemoveEnum = (fieldIndex: number, enumVal: string) => {
    setEditableFields((prev) => {
      const updated = [...prev];
      updated[fieldIndex] = {
        ...updated[fieldIndex],
        enums: updated[fieldIndex].enums.filter((v) => v !== enumVal),
      };
      return updated;
    });
  };

  // Step 3: Confirm & Persist Human Edits
  const handleConfirmAndPersist = async () => {
    if (!sourceId) return;

    setLoadingConfirm(true);
    setErrorBanner(null);

    const moduleName = discovery?.modules?.[0]?.name || sourceName || 'default';

    // Construct Human Overrides
    const overrides = {
      modules: [
        {
          module_name: moduleName,
          description: `Discovered schema module: ${moduleName}`,
        },
      ],
      fields: editableFields.map((f) => ({
        module_name: moduleName,
        source_name: f.source_name,
        source_path: f.source_path,
        canonical_name: f.canonical_name,
        data_type: f.data_type,
        semantic_type: f.semantic_type,
        description: f.description,
        is_nullable: !f.is_mandatory,
      })),
      enums: editableFields.flatMap((f) =>
        f.enums.map((val) => ({
          module_name: moduleName,
          field_name: f.source_name,
          value: val,
          description: null,
        }))
      ),
      mandatory_fields: editableFields
        .filter((f) => f.is_mandatory)
        .map((f) => ({
          module_name: moduleName,
          field_name: f.source_name,
          reason: f.mandatory_reason || 'Verified required field',
        })),
      relationships: [],
    };

    try {
      const res = await fetch(`${API_BASE}/${sourceId}/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ overrides }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Persistence failed');

      setSourceStatus('semantic_confirmed');
      setCurrentStep(3);

      // Auto-trigger ingestion
      handleIngestRecords(sourceId);
    } catch (err: any) {
      setErrorBanner(`Persistence Error: ${err.message}`);
    } finally {
      setLoadingConfirm(false);
    }
  };

  // Ingestion
  const handleIngestRecords = async (sId?: number) => {
    const targetSourceId = sId || sourceId;
    if (!targetSourceId) return;

    setLoadingIngest(true);
    setErrorBanner(null);

    try {
      const res = await fetch(`${API_BASE}/${targetSourceId}/ingest`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Ingestion failed');

      setIngestionSummary(data);
      setSourceStatus('ingested');
      await fetchIngestedData(targetSourceId);
    } catch (err: any) {
      setErrorBanner(`Ingestion Error: ${err.message}`);
    } finally {
      setLoadingIngest(false);
    }
  };

  // Fetch Ingested Records
  const fetchIngestedData = async (sId: number) => {
    try {
      const q = `query {
  dataRecords(sourceId: ${sId}, limit: 50) {
    totalCount
    items {
      id
      moduleId
      data
    }
  }
}`;
      setGraphqlQuery(q);

      const res = await fetch(GRAPHQL_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: q }),
      });
      const data = await res.json();
      if (data?.data?.dataRecords) {
        setRecords(data.data.dataRecords.items || []);
        setRecordsCount(data.data.dataRecords.totalCount || 0);
      }
    } catch {
      // ignore
    }
  };

  // Run Custom GraphQL
  const handleRunGraphQL = async () => {
    setGraphqlLoading(true);
    try {
      const res = await fetch(GRAPHQL_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: graphqlQuery }),
      });
      const data = await res.json();
      setGraphqlResult(JSON.stringify(data, null, 2));
    } catch (err: any) {
      setGraphqlResult(`Error: ${err.message}`);
    } finally {
      setGraphqlLoading(false);
    }
  };

  // Reset
  const handleReset = () => {
    setSourceId(null);
    setSourceStatus('pending');
    setDiscovery(null);
    setFile(null);
    setSourceName('');
    setEditableFields([]);
    setRecords([]);
    setRecordsCount(0);
    setIngestionSummary(null);
    setErrorBanner(null);
    setCurrentStep(1);
  };

  // Drag Drop Handlers
  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') setDragActive(true);
    else if (e.type === 'dragleave') setDragActive(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files?.[0]) {
      const f = e.dataTransfer.files[0];
      setFile(f);
      if (!sourceName) setSourceName(f.name.replace(/\.[^/.]+$/, ''));
      setErrorBanner(null);
    }
  };

  const filteredRecords = records.filter((r) => {
    if (!recordsSearch.trim()) return true;
    return JSON.stringify(r.data).toLowerCase().includes(recordsSearch.toLowerCase());
  });

  return (
    <div
      className="app-container app-container-with-bg"
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '100vh',
        width: '100vw',
        overflow: 'hidden',
        backgroundColor: '#0A0A0A',
        color: '#FFFFFF',
        fontFamily: 'var(--font-sometype-mono), monospace, sans-serif',
      }}
    >
      <BackgroundLayer theme={theme} />

      {/* ── TOP HEADER ──────────────────────────────────────────────── */}
      <header
        style={{
          position: 'relative',
          zIndex: 20,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '12px 24px',
          borderBottom: '1px solid rgba(212, 175, 55, 0.25)',
          background: 'rgba(10, 10, 10, 0.85)',
          backdropFilter: 'blur(16px)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <button
            onClick={() => router.push('/')}
            title="Return to Ask AI Chat"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              background: 'transparent',
              border: 'none',
              color: 'inherit',
              cursor: 'pointer',
              padding: 0,
            }}
          >
            <div
              style={{
                width: 32,
                height: 32,
                borderRadius: 8,
                background: 'linear-gradient(135deg, rgba(212,175,55,0.2) 0%, rgba(245,194,73,0.1) 100%)',
                border: '1px solid rgba(212, 175, 55, 0.4)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Image src="/icon.png" alt="Ask AI" width={20} height={20} style={{ borderRadius: 4 }} />
            </div>
            <div style={{ textAlign: 'left' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ fontWeight: 700, fontSize: 15, color: '#fff' }}>Ask AI</span>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 600,
                    textTransform: 'uppercase',
                    color: '#d4af37',
                    background: 'rgba(212, 175, 55, 0.15)',
                    padding: '2px 8px',
                    borderRadius: 999,
                    border: '1px solid rgba(212, 175, 55, 0.3)',
                  }}
                >
                  Schema Breakdown
                </span>
              </div>
            </div>
          </button>
        </div>

        {/* Center: Stage Navigator */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {[
            { num: 1, label: 'Source' },
            { num: 2, label: 'Review & Edit Schema' },
            { num: 3, label: 'Data & Query' },
          ].map((st, i) => (
            <React.Fragment key={st.num}>
              <div
                onClick={() => {
                  if (st.num === 1) setCurrentStep(1);
                  if (st.num === 2 && sourceId) setCurrentStep(2);
                  if (st.num === 3 && sourceStatus === 'ingested') setCurrentStep(3);
                }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '4px 10px',
                  borderRadius: 6,
                  background: currentStep === st.num ? 'rgba(212, 175, 55, 0.15)' : 'transparent',
                  border: currentStep === st.num ? '1px solid rgba(212, 175, 55, 0.4)' : '1px solid transparent',
                  color: currentStep === st.num ? '#d4af37' : '#94a3b8',
                  fontSize: 12,
                  fontWeight: currentStep === st.num ? 700 : 500,
                  cursor: (st.num === 1 || (st.num === 2 && sourceId) || (st.num === 3 && sourceStatus === 'ingested')) ? 'pointer' : 'default',
                  opacity: (st.num === 1 || (st.num === 2 && sourceId) || (st.num === 3 && sourceStatus === 'ingested')) ? 1 : 0.4,
                }}
              >
                <span
                  style={{
                    width: 18,
                    height: 18,
                    borderRadius: '50%',
                    background: currentStep === st.num ? '#d4af37' : 'rgba(255, 255, 255, 0.1)',
                    color: currentStep === st.num ? '#000' : '#fff',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 10,
                    fontWeight: 700,
                  }}
                >
                  {st.num}
                </span>
                <span>{st.label}</span>
              </div>
              {i < 2 && <IconChevronRight size={14} color="#64748b" />}
            </React.Fragment>
          ))}
        </div>

        {/* Right Header Actions */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {sourceId && (
            <span
              style={{
                fontSize: 11,
                padding: '4px 8px',
                borderRadius: 6,
                background: 'rgba(255, 255, 255, 0.05)',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                color: '#94a3b8',
              }}
            >
              ID #{sourceId} • <span style={{ color: '#4ade80' }}>{sourceStatus}</span>
            </span>
          )}

          <button
            onClick={handleReset}
            title="Reset Workspace"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 4,
              padding: '6px 10px',
              borderRadius: 6,
              background: 'transparent',
              border: '1px solid rgba(255, 255, 255, 0.15)',
              color: '#94a3b8',
              fontSize: 11,
              cursor: 'pointer',
            }}
          >
            <IconRefresh size={13} />
            <span>Reset</span>
          </button>

          <button
            onClick={() => router.push('/')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '6px 12px',
              borderRadius: 6,
              background: 'linear-gradient(135deg, #d4af37 0%, #f5c249 100%)',
              border: 'none',
              color: '#000000',
              fontSize: 11,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            <IconArrowLeft size={13} />
            <span>Chat</span>
          </button>
        </div>
      </header>

      {/* ── ERROR BANNER ────────────────────────────────────────────── */}
      {errorBanner && (
        <div
          style={{
            margin: '8px 24px 0 24px',
            padding: '8px 14px',
            borderRadius: 8,
            background: 'rgba(239, 68, 68, 0.15)',
            border: '1px solid rgba(239, 68, 68, 0.4)',
            color: '#fca5a5',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            fontSize: 12,
            zIndex: 30,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <IconAlertCircle size={16} color="#ef4444" />
            <span>{errorBanner}</span>
          </div>
          <button
            onClick={() => setErrorBanner(null)}
            style={{ background: 'transparent', border: 'none', color: '#fca5a5', cursor: 'pointer' }}
          >
            <IconX size={14} />
          </button>
        </div>
      )}

      {/* ── MAIN WORKSPACE ─────────────────────────────────────────── */}
      <main
        style={{
          flex: 1,
          padding: '16px 24px 24px 24px',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          maxWidth: 1600,
          margin: '0 auto',
          width: '100%',
          boxSizing: 'border-box',
        }}
      >
        {/* ══════════════════════════════════════════════════════════════
            STEP 1: SOURCE CONNECT & DISCOVERY
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 1 && (
          <div
            style={{
              maxWidth: 640,
              margin: '30px auto',
              width: '100%',
              background: 'rgba(18, 18, 18, 0.85)',
              border: '1px solid rgba(212, 175, 55, 0.3)',
              borderRadius: 14,
              padding: 24,
              boxShadow: '0 12px 40px rgba(0, 0, 0, 0.5)',
              backdropFilter: 'blur(20px)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div
                  style={{
                    padding: 8,
                    borderRadius: 8,
                    background: 'rgba(212, 175, 55, 0.15)',
                    color: '#d4af37',
                  }}
                >
                  <IconUpload size={20} />
                </div>
                <div>
                  <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#fff' }}>
                    Connect Data Source
                  </h2>
                  <span style={{ fontSize: 11, color: '#94a3b8' }}>
                    Upload CSV or Excel dataset to begin schema extraction
                  </span>
                </div>
              </div>

              <button
                onClick={loadDemoCSV}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#d4af37',
                  fontSize: 11,
                  textDecoration: 'underline',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                }}
              >
                <IconSparkles size={12} />
                Load Demo CSV
              </button>
            </div>

            {/* Inputs */}
            <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr', gap: 12, marginBottom: 14 }}>
              <div>
                <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                  User ID
                </label>
                <input
                  type="text"
                  value={userId}
                  onChange={(e) => setUserId(e.target.value)}
                  style={{
                    width: '100%',
                    background: 'rgba(0, 0, 0, 0.5)',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    borderRadius: 8,
                    padding: '8px 10px',
                    color: '#fff',
                    fontSize: 12,
                    boxSizing: 'border-box',
                  }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                  Source Alias (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Asset Registry"
                  value={sourceName}
                  onChange={(e) => setSourceName(e.target.value)}
                  style={{
                    width: '100%',
                    background: 'rgba(0, 0, 0, 0.5)',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    borderRadius: 8,
                    padding: '8px 10px',
                    color: '#fff',
                    fontSize: 12,
                    boxSizing: 'border-box',
                  }}
                />
              </div>
            </div>

            {/* Dropzone */}
            <div
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              style={{
                border: dragActive
                  ? '2px dashed #d4af37'
                  : file
                  ? '1px solid rgba(34, 197, 94, 0.4)'
                  : '1px dashed rgba(212, 175, 55, 0.35)',
                background: dragActive
                  ? 'rgba(212, 175, 55, 0.1)'
                  : file
                  ? 'rgba(34, 197, 94, 0.05)'
                  : 'rgba(0, 0, 0, 0.35)',
                borderRadius: 10,
                padding: '28px 16px',
                textAlign: 'center',
                cursor: 'pointer',
                transition: 'all 0.2s',
                marginBottom: 18,
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                style={{ display: 'none' }}
                onChange={(e) => {
                  if (e.target.files?.[0]) {
                    const f = e.target.files[0];
                    setFile(f);
                    if (!sourceName) setSourceName(f.name.replace(/\.[^/.]+$/, ''));
                    setErrorBanner(null);
                  }
                }}
              />
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                {file ? (
                  <>
                    <IconFileSpreadsheet size={36} color="#22c55e" />
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#4ade80' }}>{file.name}</span>
                    <span style={{ fontSize: 11, color: '#94a3b8' }}>
                      {(file.size / 1024).toFixed(1)} KB • Click to change file
                    </span>
                  </>
                ) : (
                  <>
                    <IconUpload size={32} color="#d4af37" />
                    <span style={{ fontSize: 13, fontWeight: 600, color: '#f1f5f9' }}>
                      Drop CSV or Excel here, or <span style={{ color: '#d4af37' }}>Browse</span>
                    </span>
                    <span style={{ fontSize: 11, color: '#94a3b8' }}>Supports .csv, .xlsx, .xls</span>
                  </>
                )}
              </div>
            </div>

            {/* Action */}
            <button
              onClick={handleUploadAndDiscover}
              disabled={loadingDiscovery || !file}
              style={{
                width: '100%',
                padding: '12px 16px',
                borderRadius: 8,
                background: loadingDiscovery
                  ? 'rgba(212, 175, 55, 0.25)'
                  : 'linear-gradient(135deg, #d4af37 0%, #f5c249 100%)',
                border: 'none',
                color: '#000',
                fontSize: 13,
                fontWeight: 700,
                cursor: loadingDiscovery || !file ? 'not-allowed' : 'pointer',
                opacity: loadingDiscovery || !file ? 0.6 : 1,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
              }}
            >
              {loadingDiscovery ? (
                <>
                  <IconRefresh size={16} className="animate-spin" />
                  <span>Parsing & Discovering Schema...</span>
                </>
              ) : (
                <>
                  <IconSparkles size={16} />
                  <span>Discover & Analyze Schema</span>
                </>
              )}
            </button>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            STEP 2: HUMAN-EDITABLE SEMANTIC SCHEMA REVIEW
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 2 && (
          <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 14 }}>
            {/* Header Control Bar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '12px 18px',
                borderRadius: 10,
                background: 'rgba(18, 18, 18, 0.85)',
                border: '1px solid rgba(212, 175, 55, 0.25)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span style={{ fontSize: 14, fontWeight: 700, color: '#fff' }}>
                  Semantic Schema Review & Edit
                </span>
                <span
                  style={{
                    fontSize: 11,
                    padding: '3px 8px',
                    borderRadius: 999,
                    background: 'rgba(212, 175, 55, 0.15)',
                    color: '#d4af37',
                    border: '1px solid rgba(212, 175, 55, 0.3)',
                  }}
                >
                  {editableFields.length} Fields Discovered
                </span>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>
                  Source: <strong>{discovery?.modules?.[0]?.name || sourceName}</strong>
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <button
                  onClick={() => runSemanticAnalysis()}
                  disabled={loadingAnalysis}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'transparent',
                    border: '1px solid rgba(212, 175, 55, 0.3)',
                    color: '#d4af37',
                    fontSize: 11,
                    cursor: loadingAnalysis ? 'not-allowed' : 'pointer',
                  }}
                >
                  <IconBrain size={14} />
                  <span>{loadingAnalysis ? 'Analyzing...' : 'Re-run AI Agent'}</span>
                </button>

                <button
                  onClick={handleConfirmAndPersist}
                  disabled={loadingConfirm || loadingAnalysis || editableFields.length === 0}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '8px 16px',
                    borderRadius: 6,
                    background: loadingConfirm
                      ? 'rgba(34, 197, 94, 0.3)'
                      : 'linear-gradient(135deg, #22c55e 0%, #16a34a 100%)',
                    border: 'none',
                    color: '#000',
                    fontSize: 12,
                    fontWeight: 700,
                    cursor: loadingConfirm || loadingAnalysis || editableFields.length === 0 ? 'not-allowed' : 'pointer',
                    boxShadow: '0 0 14px rgba(34, 197, 94, 0.3)',
                  }}
                >
                  {loadingConfirm ? (
                    <>
                      <IconRefresh size={14} className="animate-spin" />
                      <span>Saving Schema...</span>
                    </>
                  ) : (
                    <>
                      <IconCheck size={14} stroke={3} />
                      <span>Confirm & Save to Database</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Content Area: Loading Shimmer OR Editable Data Grid */}
            <div
              style={{
                flex: 1,
                overflowY: 'auto',
                background: 'rgba(18, 18, 18, 0.75)',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: 12,
                padding: 16,
              }}
            >
              {loadingAnalysis ? (
                /* Sleek Shimmer Skeleton Loading */
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: 20 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                    <IconBrain size={24} color="#d4af37" className="animate-pulse" />
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 700, color: '#fff' }}>
                        AI Semantic Agent is analyzing your dataset...
                      </div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>
                        Inferring canonical names, data types, constraints, and extracting enums
                      </div>
                    </div>
                  </div>

                  {[1, 2, 3, 4, 5, 6].map((sk) => (
                    <div
                      key={sk}
                      style={{
                        height: 48,
                        borderRadius: 8,
                        background: 'rgba(255, 255, 255, 0.04)',
                        border: '1px solid rgba(255, 255, 255, 0.05)',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 16,
                        padding: '0 16px',
                      }}
                    >
                      <div style={{ width: 120, height: 16, background: 'rgba(255, 255, 255, 0.08)', borderRadius: 4 }} />
                      <div style={{ width: 140, height: 16, background: 'rgba(212, 175, 55, 0.15)', borderRadius: 4 }} />
                      <div style={{ width: 90, height: 16, background: 'rgba(255, 255, 255, 0.08)', borderRadius: 4 }} />
                      <div style={{ width: 100, height: 16, background: 'rgba(255, 255, 255, 0.08)', borderRadius: 4 }} />
                      <div style={{ flex: 1, height: 16, background: 'rgba(255, 255, 255, 0.05)', borderRadius: 4 }} />
                    </div>
                  ))}
                </div>
              ) : editableFields.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '60px 0', color: '#64748b' }}>
                  <IconTable size={40} color="rgba(212, 175, 55, 0.3)" />
                  <p style={{ margin: '12px 0 0 0', fontSize: 13 }}>No fields loaded. Click &ldquo;Re-run AI Agent&rdquo; above.</p>
                </div>
              ) : (
                /* ── THE EDITABLE TABLE ── */
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, textAlign: 'left' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(212, 175, 55, 0.3)', color: '#d4af37' }}>
                      <th style={{ padding: '8px 12px', width: 160 }}>Source Column</th>
                      <th style={{ padding: '8px 12px', width: 180 }}>Canonical Name (Editable)</th>
                      <th style={{ padding: '8px 12px', width: 120 }}>Data Type</th>
                      <th style={{ padding: '8px 12px', width: 140 }}>Semantic Role</th>
                      <th style={{ padding: '8px 12px', width: 100 }}>Required?</th>
                      <th style={{ padding: '8px 12px' }}>Allowed Values / Enums (Editable)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {editableFields.map((field, idx) => (
                      <tr
                        key={idx}
                        style={{
                          borderBottom: '1px solid rgba(255, 255, 255, 0.06)',
                          background: idx % 2 === 0 ? 'transparent' : 'rgba(255, 255, 255, 0.02)',
                        }}
                      >
                        {/* Source Name */}
                        <td style={{ padding: '10px 12px', fontWeight: 600, color: '#f1f5f9' }}>
                          {field.source_name}
                        </td>

                        {/* Canonical Name (Editable Input) */}
                        <td style={{ padding: '10px 12px' }}>
                          <input
                            type="text"
                            value={field.canonical_name}
                            onChange={(e) => handleFieldChange(idx, 'canonical_name', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(212, 175, 55, 0.3)',
                              borderRadius: 6,
                              padding: '5px 8px',
                              color: '#d4af37',
                              fontFamily: 'monospace',
                              fontSize: 12,
                              outline: 'none',
                              boxSizing: 'border-box',
                            }}
                          />
                        </td>

                        {/* Data Type (Dropdown) */}
                        <td style={{ padding: '10px 12px' }}>
                          <select
                            value={field.data_type}
                            onChange={(e) => handleFieldChange(idx, 'data_type', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 6,
                              padding: '5px 6px',
                              color: '#fff',
                              fontSize: 11,
                              outline: 'none',
                              boxSizing: 'border-box',
                            }}
                          >
                            {DATA_TYPES.map((dt) => (
                              <option key={dt} value={dt}>
                                {dt}
                              </option>
                            ))}
                          </select>
                        </td>

                        {/* Semantic Role (Dropdown) */}
                        <td style={{ padding: '10px 12px' }}>
                          <select
                            value={field.semantic_type}
                            onChange={(e) => handleFieldChange(idx, 'semantic_type', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 6,
                              padding: '5px 6px',
                              color:
                                field.semantic_type === 'identifier'
                                  ? '#60a5fa'
                                  : field.semantic_type === 'status'
                                  ? '#fbbf24'
                                  : field.semantic_type === 'currency'
                                  ? '#34d399'
                                  : '#f1f5f9',
                              fontSize: 11,
                              fontWeight: 600,
                              outline: 'none',
                              boxSizing: 'border-box',
                            }}
                          >
                            {SEMANTIC_TYPES.map((st) => (
                              <option key={st} value={st}>
                                {st}
                              </option>
                            ))}
                          </select>
                        </td>

                        {/* Required Toggle */}
                        <td style={{ padding: '10px 12px' }}>
                          <button
                            type="button"
                            onClick={() => handleFieldChange(idx, 'is_mandatory', !field.is_mandatory)}
                            style={{
                              padding: '3px 8px',
                              borderRadius: 4,
                              border: field.is_mandatory
                                ? '1px solid rgba(239, 68, 68, 0.4)'
                                : '1px solid rgba(255, 255, 255, 0.15)',
                              background: field.is_mandatory ? 'rgba(239, 68, 68, 0.15)' : 'transparent',
                              color: field.is_mandatory ? '#f87171' : '#94a3b8',
                              fontSize: 10,
                              fontWeight: 700,
                              cursor: 'pointer',
                            }}
                          >
                            {field.is_mandatory ? 'REQUIRED' : 'NULLABLE'}
                          </button>
                        </td>

                        {/* Enums (Chips with remove + add input) */}
                        <td style={{ padding: '10px 12px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 4 }}>
                            {field.enums.map((enVal) => (
                              <span
                                key={enVal}
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: 3,
                                  fontSize: 10,
                                  padding: '2px 6px',
                                  borderRadius: 4,
                                  background: 'rgba(212, 175, 55, 0.15)',
                                  color: '#fef08a',
                                  border: '1px solid rgba(212, 175, 55, 0.3)',
                                }}
                              >
                                {enVal}
                                <IconX
                                  size={10}
                                  style={{ cursor: 'pointer', opacity: 0.7 }}
                                  onClick={() => handleRemoveEnum(idx, enVal)}
                                />
                              </span>
                            ))}

                            {/* Add mini input */}
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                              <input
                                type="text"
                                placeholder="+ Add"
                                value={newEnumInputs[field.source_name] || ''}
                                onChange={(e) =>
                                  setNewEnumInputs((prev) => ({
                                    ...prev,
                                    [field.source_name]: e.target.value,
                                  }))
                                }
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') {
                                    e.preventDefault();
                                    handleAddEnum(idx, field.source_name);
                                  }
                                }}
                                style={{
                                  width: 65,
                                  background: 'rgba(0, 0, 0, 0.4)',
                                  border: '1px solid rgba(255, 255, 255, 0.1)',
                                  borderRadius: 4,
                                  padding: '2px 4px',
                                  color: '#fff',
                                  fontSize: 10,
                                  outline: 'none',
                                }}
                              />
                              {(newEnumInputs[field.source_name] || '').trim() && (
                                <button
                                  type="button"
                                  onClick={() => handleAddEnum(idx, field.source_name)}
                                  style={{
                                    background: '#d4af37',
                                    border: 'none',
                                    borderRadius: 3,
                                    padding: '2px 4px',
                                    color: '#000',
                                    fontSize: 10,
                                    cursor: 'pointer',
                                  }}
                                >
                                  <IconPlus size={10} stroke={3} />
                                </button>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            STEP 3: INGESTED DATA & GRAPHQL TESTER
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 3 && (
          <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 14 }}>
            {/* Header / Summary */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '12px 18px',
                borderRadius: 10,
                background: 'rgba(18, 18, 18, 0.85)',
                border: '1px solid rgba(34, 197, 94, 0.3)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span style={{ fontSize: 14, fontWeight: 700, color: '#fff' }}>
                  PostgreSQL Data Ingestion
                </span>
                <span
                  style={{
                    fontSize: 11,
                    padding: '3px 8px',
                    borderRadius: 999,
                    background: 'rgba(34, 197, 94, 0.15)',
                    color: '#4ade80',
                    border: '1px solid rgba(34, 197, 94, 0.3)',
                  }}
                >
                  {recordsCount} Rows in data_records
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                {/* Search */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    background: 'rgba(0, 0, 0, 0.5)',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    borderRadius: 6,
                    padding: '4px 8px',
                  }}
                >
                  <IconSearch size={14} color="#94a3b8" />
                  <input
                    type="text"
                    placeholder="Search rows..."
                    value={recordsSearch}
                    onChange={(e) => setRecordsSearch(e.target.value)}
                    style={{
                      background: 'transparent',
                      border: 'none',
                      color: '#fff',
                      fontSize: 11,
                      outline: 'none',
                      width: 130,
                    }}
                  />
                </div>

                <button
                  onClick={() => setGraphqlOpen(!graphqlOpen)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: graphqlOpen ? 'rgba(212, 175, 55, 0.25)' : 'rgba(255, 255, 255, 0.05)',
                    border: '1px solid rgba(212, 175, 55, 0.3)',
                    color: '#d4af37',
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  <IconCode size={14} />
                  <span>{graphqlOpen ? 'Close GraphQL' : 'GraphQL Studio'}</span>
                </button>

                <button
                  onClick={() => sourceId && handleIngestRecords(sourceId)}
                  disabled={loadingIngest}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'rgba(255, 255, 255, 0.08)',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    color: '#fff',
                    fontSize: 11,
                    cursor: loadingIngest ? 'not-allowed' : 'pointer',
                  }}
                >
                  <IconRefresh size={13} className={loadingIngest ? 'animate-spin' : ''} />
                  <span>{loadingIngest ? 'Re-ingesting...' : 'Re-ingest'}</span>
                </button>
              </div>
            </div>

            {/* Optional GraphQL Drawer */}
            {graphqlOpen && (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: 12,
                  height: 220,
                  background: 'rgba(12, 12, 12, 0.95)',
                  border: '1px solid rgba(212, 175, 55, 0.25)',
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span style={{ fontSize: 10, textTransform: 'uppercase', color: '#94a3b8' }}>GraphQL Query</span>
                    <button
                      onClick={handleRunGraphQL}
                      disabled={graphqlLoading}
                      style={{
                        padding: '3px 8px',
                        borderRadius: 4,
                        background: 'linear-gradient(135deg, #d4af37, #f5c249)',
                        border: 'none',
                        color: '#000',
                        fontSize: 10,
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 4,
                      }}
                    >
                      <IconPlayerPlay size={10} fill="#000" />
                      <span>{graphqlLoading ? 'Running...' : 'Execute'}</span>
                    </button>
                  </div>
                  <textarea
                    value={graphqlQuery}
                    onChange={(e) => setGraphqlQuery(e.target.value)}
                    style={{
                      flex: 1,
                      background: 'rgba(0, 0, 0, 0.6)',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: 6,
                      color: '#f8fafc',
                      fontFamily: 'monospace',
                      fontSize: 11,
                      padding: 8,
                      outline: 'none',
                      resize: 'none',
                    }}
                  />
                </div>
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <span style={{ fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 6 }}>
                    Result
                  </span>
                  <pre
                    style={{
                      margin: 0,
                      flex: 1,
                      background: 'rgba(0, 0, 0, 0.6)',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: 6,
                      color: '#38bdf8',
                      fontFamily: 'monospace',
                      fontSize: 10,
                      padding: 8,
                      overflowY: 'auto',
                    }}
                  >
                    {graphqlResult || '// Click Execute to run GraphQL query'}
                  </pre>
                </div>
              </div>
            )}

            {/* Ingested Records Table */}
            <div
              style={{
                flex: 1,
                overflowY: 'auto',
                background: 'rgba(18, 18, 18, 0.75)',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: 12,
                padding: 14,
              }}
            >
              {loadingIngest ? (
                <div style={{ textAlign: 'center', padding: '60px 0', color: '#94a3b8' }}>
                  <IconRefresh size={32} color="#22c55e" className="animate-spin" />
                  <p style={{ margin: '12px 0 0 0', fontSize: 13 }}>Streaming records into PostgreSQL data_records...</p>
                </div>
              ) : filteredRecords.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '60px 0', color: '#64748b' }}>
                  <IconDatabase size={40} color="rgba(212, 175, 55, 0.3)" />
                  <p style={{ margin: '12px 0 0 0', fontSize: 13 }}>No records found.</p>
                </div>
              ) : (
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, textAlign: 'left' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(212, 175, 55, 0.3)', color: '#d4af37' }}>
                      <th style={{ padding: '8px 12px', width: 60 }}># ID</th>
                      {Object.keys(filteredRecords[0]?.data || {}).map((col) => (
                        <th key={col} style={{ padding: '8px 12px', color: '#fff' }}>
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRecords.map((r, i) => (
                      <tr
                        key={r.id || i}
                        style={{
                          borderBottom: '1px solid rgba(255, 255, 255, 0.05)',
                          background: i % 2 === 0 ? 'transparent' : 'rgba(255, 255, 255, 0.02)',
                        }}
                      >
                        <td style={{ padding: '8px 12px', color: '#94a3b8', fontFamily: 'monospace' }}>
                          #{r.id}
                        </td>
                        {Object.keys(filteredRecords[0]?.data || {}).map((col) => (
                          <td key={col} style={{ padding: '8px 12px', color: '#f1f5f9' }}>
                            {String(r.data?.[col] ?? '')}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
