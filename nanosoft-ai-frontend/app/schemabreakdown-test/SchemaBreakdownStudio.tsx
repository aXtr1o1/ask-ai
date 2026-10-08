'use client';

import React, { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import BackgroundLayer from '../components/BackgroundLayer';
import { useTheme } from '../components/useTheme';
import styles from './SchemaBreakdownStudio.module.css';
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
  IconApi,
  IconTrash,
  IconLayersLinked,
  IconSettings,
  IconDeviceFloppy,
  IconHistory,
} from '@tabler/icons-react';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL 
  ? `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/schemabreakdown`
  : 'http://127.0.0.1:8001/api/schemabreakdown';

const GRAPHQL_ENDPOINT = process.env.NEXT_PUBLIC_API_BASE_URL
  ? `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/schemabreakdown/graphql`
  : 'http://127.0.0.1:8001/api/schemabreakdown/graphql';

interface DiscoveredField {
  name: string;
  data_type: string;
  nullable: boolean;
  sample_values?: any[];
}

interface DiscoveredModule {
  id?: number;
  name: string;
  source_object?: string;
  fields: DiscoveredField[];
  sample_records?: Record<string, any>[];
}

interface DiscoveredSource {
  source_type: string;
  source_name: string;
  modules: DiscoveredModule[];
  endpoints?: any[];
  metadata?: Record<string, any>;
}

interface EditableField {
  module_name: string;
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

interface EditableRelationship {
  from_module: string;
  from_field: string;
  to_module: string;
  to_field: string;
  relationship_type: string;
  description?: string;
}

export default function SchemaBreakdownStudio() {
  const router = useRouter();
  const { theme } = useTheme();

  // Workflow Stages (Strictly matching System Workflow Diagram):
  // 1 = Source Ingestion (Upload CSV/Excel or REST API)
  // 2 = Human Confirmation 1 (Discovered Structure Review & Correction)
  // 3 = Human Confirmation 2 (AI Semantic Schema Review & Edit)
  // 4 = Data Persistence & GraphQL Query Layer
  const [currentStep, setCurrentStep] = useState<number>(1);

  // Source Mode: 'file' | 'api'
  const [sourceMode, setSourceMode] = useState<'file' | 'api'>('file');

  // Source Config (File)
  const [userId, setUserId] = useState<string>('590');
  const [sourceName, setSourceName] = useState<string>('');
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState<boolean>(false);
  const [showConfig, setShowConfig] = useState<boolean>(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Retrieve stored userId if available
  useEffect(() => {
    try {
      const stored = localStorage.getItem('userId');
      if (stored && stored.trim()) {
        setUserId(stored.trim());
      }
    } catch {
      // ignore
    }
  }, []);

  // Source Config (REST API)
  const [apiUrl, setApiUrl] = useState<string>('');
  const [apiMethod, setApiMethod] = useState<'GET' | 'POST'>('GET');
  const [apiDataPath, setApiDataPath] = useState<string>('');
  const [apiHeaders, setApiHeaders] = useState<string>('');
  const [apiBody, setApiBody] = useState<string>('');
  const [showAdvancedApi, setShowAdvancedApi] = useState<boolean>(false);

  // Active Source & Discovery State
  const [sourceId, setSourceId] = useState<number | null>(null);
  const [sourceStatus, setSourceStatus] = useState<string>('pending');
  const [discovery, setDiscovery] = useState<DiscoveredSource | null>(null);
  const [selectedModule, setSelectedModule] = useState<string>('');

  // Stage 2: Human Confirmation 1 State
  const [editingModuleName, setEditingModuleName] = useState<string | null>(null);
  const [newModuleNameInput, setNewModuleNameInput] = useState<string>('');

  // Stage 3: Human Confirmation 2 State
  const [editableFields, setEditableFields] = useState<EditableField[]>([]);
  const [editableRelationships, setEditableRelationships] = useState<EditableRelationship[]>([]);
  const [newEnumInputs, setNewEnumInputs] = useState<Record<string, string>>({});

  // Add Relationship Form State
  const [showAddRel, setShowAddRel] = useState<boolean>(false);
  const [newRelFromMod, setNewRelFromMod] = useState<string>('');
  const [newRelFromField, setNewRelFromField] = useState<string>('');
  const [newRelToMod, setNewRelToMod] = useState<string>('');
  const [newRelToField, setNewRelToField] = useState<string>('');
  const [newRelType, setNewRelType] = useState<string>('many_to_one');
  const [newRelDesc, setNewRelDesc] = useState<string>('');

  // Loading States
  const [loadingDiscovery, setLoadingDiscovery] = useState<boolean>(false);
  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(false);
  const [loadingConfirm, setLoadingConfirm] = useState<boolean>(false);
  const [loadingIngest, setLoadingIngest] = useState<boolean>(false);

  // Ingested records & GraphQL (Stage 4)
  const [ingestionSummary, setIngestionSummary] = useState<any>(null);
  const [records, setRecords] = useState<any[]>([]);
  const [recordsCount, setRecordsCount] = useState<number>(0);
  const [recordsSearch, setRecordsSearch] = useState<string>('');
  const [selectedRecordModule, setSelectedRecordModule] = useState<string>('all');
  const [stage4View, setStage4View] = useState<'records' | 'graphql' | 'schema'>('records');
  const [graphqlQuery, setGraphqlQuery] = useState<string>('');
  const [graphqlResult, setGraphqlResult] = useState<string | null>(null);
  const [graphqlLoading, setGraphqlLoading] = useState<boolean>(false);

  // History Drawer State
  const [showHistoryDrawer, setShowHistoryDrawer] = useState<boolean>(false);
  const [historySources, setHistorySources] = useState<any[]>([]);
  const [loadingHistory, setLoadingHistory] = useState<boolean>(false);
  const [historySearch, setHistorySearch] = useState<string>('');

  // Dynamic Add Table Modal State
  const [showAddTableModal, setShowAddTableModal] = useState<boolean>(false);
  const [newTableName, setNewTableName] = useState<string>('');
  const [newTableDesc, setNewTableDesc] = useState<string>('');
  const [newTableFields, setNewTableFields] = useState<
    { name: string; data_type: string; is_mandatory: boolean }[]
  >([
    { name: 'id', data_type: 'integer', is_mandatory: true },
    { name: 'name', data_type: 'string', is_mandatory: false },
  ]);

  // Saving Metadata in-place State
  const [savingMetadata, setSavingMetadata] = useState<boolean>(false);

  // Global Alerts & Feedback Banners
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [successBanner, setSuccessBanner] = useState<string | null>(null);

  const showSuccess = (msg: string) => {
    setSuccessBanner(msg);
    setTimeout(() => {
      setSuccessBanner((prev) => (prev === msg ? null : prev));
    }, 4500);
  };

  // Available options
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
    'foreign_key',
    'flag',
    'other',
  ];
  const RELATIONSHIP_TYPES = ['many_to_one', 'one_to_many', 'one_to_one', 'many_to_many'];

  // =========================================================================
  // STAGE 1: SOURCE INGESTION & DISCOVERY
  // =========================================================================

  const handleUploadAndDiscover = async () => {
    if (!file) {
      setErrorBanner('Please select or drop a CSV or Excel file.');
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
      if (!res.ok) throw new Error(data.detail || 'Upload and discovery failed');

      setSourceId(data.source.id);
      setSourceStatus(data.source.status || 'structure_confirmed');
      setDiscovery(data.discovery);
      const firstModName = data.discovery?.modules?.[0]?.name || '';
      setSelectedModule(firstModName);

      // Move to Stage 2: Human Confirmation 1
      setCurrentStep(2);
    } catch (err: any) {
      setErrorBanner(err.message || 'Failed to connect to backend server');
    } finally {
      setLoadingDiscovery(false);
    }
  };

  const handleConnectAPI = async () => {
    if (!apiUrl.trim()) {
      setErrorBanner('Please enter an API URL endpoint.');
      return;
    }

    let parsedHeaders: Record<string, string> | undefined;
    if (apiHeaders.trim()) {
      try {
        parsedHeaders = JSON.parse(apiHeaders.trim());
      } catch {
        setErrorBanner('Request Headers must be valid JSON, e.g. {"Authorization": "Bearer ..."}');
        return;
      }
    }

    let parsedBody: any | undefined;
    if (apiBody.trim()) {
      try {
        parsedBody = JSON.parse(apiBody.trim());
      } catch {
        setErrorBanner('Request Body must be valid JSON');
        return;
      }
    }

    setLoadingDiscovery(true);
    setErrorBanner(null);

    try {
      const res = await fetch(`${API_BASE}/connect-api`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: parseInt(userId, 10) || 590,
          name: sourceName.trim() || 'REST API Source',
          url: apiUrl.trim(),
          method: apiMethod,
          headers: parsedHeaders,
          body: parsedBody,
          data_path: apiDataPath.trim() || undefined,
        }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'API connection and discovery failed');

      setSourceId(data.source.id);
      setSourceStatus(data.source.status || 'structure_confirmed');
      setDiscovery(data.discovery);
      const firstModName = data.discovery?.modules?.[0]?.name || '';
      setSelectedModule(firstModName);

      // Move to Stage 2: Human Confirmation 1
      setCurrentStep(2);
    } catch (err: any) {
      setErrorBanner(err.message || 'Failed to connect to backend server');
    } finally {
      setLoadingDiscovery(false);
    }
  };

  // =========================================================================
  // STAGE 2: HUMAN CONFIRMATION 1 HANDLERS (CORRECT DISCOVERED STRUCTURE)
  // =========================================================================

  const handleDiscoveredFieldChange = (modName: string, fieldIdx: number, key: keyof DiscoveredField, value: any) => {
    setDiscovery((prev) => {
      if (!prev) return prev;
      const nextModules = prev.modules.map((m) => {
        if (m.name !== modName) return m;
        const nextFields = [...(m.fields || [])];
        nextFields[fieldIdx] = { ...nextFields[fieldIdx], [key]: value };
        return { ...m, fields: nextFields };
      });
      return { ...prev, modules: nextModules };
    });
  };

  const handleRemoveDiscoveredField = (modName: string, fieldIdx: number) => {
    setDiscovery((prev) => {
      if (!prev) return prev;
      const nextModules = prev.modules.map((m) => {
        if (m.name !== modName) return m;
        const nextFields = (m.fields || []).filter((_, idx) => idx !== fieldIdx);
        return { ...m, fields: nextFields };
      });
      return { ...prev, modules: nextModules };
    });
  };

  const handleAddDiscoveredField = (modName: string) => {
    setDiscovery((prev) => {
      if (!prev) return prev;
      const nextModules = prev.modules.map((m) => {
        if (m.name !== modName) return m;
        const newField: DiscoveredField = {
          name: `field_${(m.fields?.length || 0) + 1}`,
          data_type: 'string',
          nullable: true,
          sample_values: [],
        };
        return { ...m, fields: [...(m.fields || []), newField] };
      });
      return { ...prev, modules: nextModules };
    });
  };

  const handleRenameDiscoveredModule = (oldName: string, newName: string) => {
    const trimmed = newName.trim();
    if (!trimmed || trimmed === oldName) {
      setEditingModuleName(null);
      return;
    }
    setDiscovery((prev) => {
      if (!prev) return prev;
      const nextModules = prev.modules.map((m) => {
        if (m.name === oldName) return { ...m, name: trimmed };
        return m;
      });
      return { ...prev, modules: nextModules };
    });
    if (selectedModule === oldName) {
      setSelectedModule(trimmed);
    }
    setEditingModuleName(null);
  };

  // =========================================================================
  // STAGE 2 -> STAGE 3: RUN SEMANTIC ANALYSIS AGENT
  // =========================================================================

  const runSemanticAnalysis = async (sId?: number) => {
    const targetSourceId = sId || sourceId;
    if (!targetSourceId) return;

    setLoadingAnalysis(true);
    setErrorBanner(null);

    try {
      // Pass human-confirmed discovery structure to the backend
      const res = await fetch(`${API_BASE}/${targetSourceId}/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ discovery_overrides: discovery }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Semantic Analysis failed');

      const analysis = data.analysis;
      setSourceStatus('understood');

      // Populate Editable Fields across all modules
      const discMods = discovery?.modules || [];
      const fieldsFromAI = analysis.fields || [];

      const initialFields: EditableField[] = [];

      fieldsFromAI.forEach((f: any) => {
        const modName = f.module_name || discMods[0]?.name || 'default';
        const isMandatory = (analysis.mandatory_fields || []).some(
          (mf: any) =>
            (mf.module_name === modName || !mf.module_name) &&
            (mf.field_name === f.source_name || mf.field_name === f.canonical_name)
        );
        const mReason = (analysis.mandatory_fields || []).find(
          (mf: any) =>
            (mf.module_name === modName || !mf.module_name) &&
            (mf.field_name === f.source_name || mf.field_name === f.canonical_name)
        )?.reason;

        const fieldEnums = (analysis.enums || [])
          .filter(
            (e: any) =>
              (e.module_name === modName || !e.module_name) &&
              (e.field_name === f.source_name || e.field_name === f.canonical_name)
          )
          .map((e: any) => String(e.value));

        initialFields.push({
          module_name: modName,
          source_name: f.source_name,
          source_path: f.source_path || f.source_name,
          canonical_name: f.canonical_name || f.source_name.toLowerCase().replace(/[^a-z0-9]/g, '_'),
          data_type: f.data_type || 'string',
          semantic_type: f.semantic_type || 'other',
          description: f.description || '',
          is_mandatory: isMandatory,
          mandatory_reason: mReason || '',
          enums: fieldEnums,
        });
      });

      // Fallback: If AI returned 0 fields for some module, initialize from discovery
      discMods.forEach((m) => {
        const existingForMod = initialFields.filter((f) => f.module_name === m.name);
        if (existingForMod.length === 0 && m.fields) {
          m.fields.forEach((df) => {
            initialFields.push({
              module_name: m.name,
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
      });

      setEditableFields(initialFields);
      setEditableRelationships(analysis.relationships || []);

      const firstModName = discMods[0]?.name || initialFields[0]?.module_name || '';
      setSelectedModule(firstModName);

      // Transition to Stage 3: Human Confirmation 2
      setCurrentStep(3);
    } catch (err: any) {
      setErrorBanner(`AI Analysis Error: ${err.message}`);
    } finally {
      setLoadingAnalysis(false);
    }
  };

  // =========================================================================
  // STAGE 3: HUMAN CONFIRMATION 2 HANDLERS (EDIT SEMANTIC METADATA)
  // =========================================================================

  const handleFieldChange = (index: number, key: keyof EditableField, value: any) => {
    setEditableFields((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [key]: value };
      return updated;
    });
  };

  const handleAddEnum = (fieldIndex: number, fieldKey: string) => {
    const val = (newEnumInputs[fieldKey] || '').trim();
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

    setNewEnumInputs((prev) => ({ ...prev, [fieldKey]: '' }));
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

  const handleRemoveRelationship = (relIndex: number) => {
    setEditableRelationships((prev) => prev.filter((_, idx) => idx !== relIndex));
  };

  const handleAddRelationship = () => {
    if (!newRelFromMod || !newRelFromField || !newRelToMod || !newRelToField) {
      setErrorBanner('Please select From Module, From Field, To Module, and To Field.');
      return;
    }
    const newRel: EditableRelationship = {
      from_module: newRelFromMod,
      from_field: newRelFromField,
      to_module: newRelToMod,
      to_field: newRelToField,
      relationship_type: newRelType,
      description: newRelDesc.trim() || undefined,
    };
    setEditableRelationships((prev) => [...prev, newRel]);
    setShowAddRel(false);
    setNewRelDesc('');
    setErrorBanner(null);
  };

  // =========================================================================
  // STAGE 3 -> STAGE 4: PERSIST METADATA & BULK INGEST DATA RECORDS
  // =========================================================================

  const handleConfirmAndPersist = async () => {
    if (!sourceId) return;

    setLoadingConfirm(true);
    setErrorBanner(null);

    const discMods = discovery?.modules || [];
    const moduleNames = Array.from(new Set(editableFields.map((f) => f.module_name)));
    const confirmedModules = moduleNames.map((modName) => {
      const discMod = discMods.find((m) => m.name === modName);
      return {
        module_name: modName,
        description: discMod ? `Entity module: ${discMod.name}` : `Module ${modName}`,
      };
    });

    const overrides = {
      modules: confirmedModules,
      fields: editableFields.map((f) => ({
        module_name: f.module_name,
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
          module_name: f.module_name,
          field_name: f.source_name,
          value: val,
          description: null,
        }))
      ),
      mandatory_fields: editableFields
        .filter((f) => f.is_mandatory)
        .map((f) => ({
          module_name: f.module_name,
          field_name: f.source_name,
          reason: f.mandatory_reason || 'Verified required field',
        })),
      relationships: editableRelationships.map((r) => ({
        from_module: r.from_module,
        from_field: r.from_field,
        to_module: r.to_module,
        to_field: r.to_field,
        relationship_type: r.relationship_type || 'many_to_one',
        description: r.description || null,
      })),
    };

    try {
      const res = await fetch(`${API_BASE}/${sourceId}/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(overrides),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Persistence failed');

      setSourceStatus('semantic_confirmed');
      setCurrentStep(4);

      // Auto-trigger bulk data ingestion into schemabreakdown.data_records
      handleIngestRecords(sourceId);
    } catch (err: any) {
      setErrorBanner(`Persistence Error: ${err.message}`);
    } finally {
      setLoadingConfirm(false);
    }
  };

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

  // =========================================================================
  // STAGE 4: GRAPHQL QUERIES & DATA RECORDS EXPLORER
  // =========================================================================

  const fetchIngestedData = async (sId: number) => {
    try {
      const q = `query {
  dataRecords(sourceId: ${sId}, limit: 100) {
    totalCount
    items {
      id
      sourceId
      moduleId
      userId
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

  const handleRunGraphQL = async () => {
    if (!graphqlQuery.trim()) return;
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

  // Reset Workspace
  const handleReset = () => {
    setSourceId(null);
    setSourceStatus('pending');
    setDiscovery(null);
    setFile(null);
    setSourceName('');
    setApiUrl('');
    setApiHeaders('');
    setApiBody('');
    setApiDataPath('');
    setEditableFields([]);
    setEditableRelationships([]);
    setRecords([]);
    setRecordsCount(0);
    setIngestionSummary(null);
    setErrorBanner(null);
    setSelectedModule('');
    setCurrentStep(1);

    if (typeof window !== 'undefined') {
      localStorage.removeItem('schemabreakdown_source_id');
      localStorage.removeItem('schemabreakdown_step');
      const url = new URL(window.location.href);
      url.searchParams.delete('sourceId');
      url.searchParams.delete('step');
      window.history.replaceState(null, '', url.pathname);
    }
  };

  // Fetch sources list for history drawer
  const fetchSourcesHistory = async () => {
    setLoadingHistory(true);
    try {
      const res = await fetch(`${API_BASE}/sources?user_id=${userId}`);
      if (res.ok) {
        const data = await res.json();
        setHistorySources(Array.isArray(data) ? data : []);
      }
    } catch {
      // ignore
    } finally {
      setLoadingHistory(false);
    }
  };

  // Rehydrate existing source by ID (for history clicks or page refresh)
  const loadExistingSource = async (sId: number, targetStep?: number) => {
    try {
      setLoadingDiscovery(true);
      setErrorBanner(null);

      const res = await fetch(`${API_BASE}/sources/${sId}`);
      if (!res.ok) {
        throw new Error(`Failed to load source #${sId}`);
      }
      const data = await res.json();

      setSourceId(data.id);
      setSourceName(data.name || `Source #${data.id}`);
      setSourceStatus(data.status || 'pending');

      // Populate discovery structure
      if (data.discovery_result && data.discovery_result.modules) {
        setDiscovery(data.discovery_result);
      } else if (data.modules && data.modules.length > 0) {
        setDiscovery({
          source_type: data.source_type,
          source_name: data.name,
          modules: data.modules.map((m: any) => ({
            id: m.id,
            name: m.name,
            fields: (m.fields || []).map((f: any) => ({
              name: f.source_name,
              data_type: f.data_type,
              nullable: f.is_nullable,
            })),
            sample_records: [],
          })),
        });
      }

      // Populate editable fields & relationships
      if (data.modules && data.modules.length > 0) {
        const fields: EditableField[] = [];
        data.modules.forEach((m: any) => {
          (m.fields || []).forEach((f: any) => {
            fields.push({
              module_name: m.name,
              source_name: f.source_name,
              source_path: f.source_path || f.source_name,
              canonical_name: f.canonical_name || f.source_name,
              data_type: f.data_type || 'string',
              semantic_type: f.semantic_type || 'other',
              description: f.description || '',
              is_mandatory: f.is_mandatory || !f.is_nullable,
              mandatory_reason: f.mandatory_reason || '',
              enums: f.enums || [],
            });
          });
        });
        setEditableFields(fields);

        const rels: EditableRelationship[] = (data.relationships || []).map((r: any) => ({
          from_module: r.from_module_name || r.from_module,
          from_field: r.from_source_name || r.from_field,
          to_module: r.to_module_name || r.to_module,
          to_field: r.to_source_name || r.to_field,
          relationship_type: r.relationship_type || 'many_to_one',
          description: r.description || '',
        }));
        setEditableRelationships(rels);

        if (data.modules[0]) {
          setSelectedModule(data.modules[0].name);
        }
      } else if (data.semantic_draft && data.semantic_draft.fields) {
        const draft = data.semantic_draft;
        const fields: EditableField[] = (draft.fields || []).map((f: any) => ({
          module_name: f.module_name,
          source_name: f.source_name,
          source_path: f.source_path || f.source_name,
          canonical_name: f.canonical_name || f.source_name,
          data_type: f.data_type || 'string',
          semantic_type: f.semantic_type || 'other',
          description: f.description || '',
          is_mandatory: !f.is_nullable,
          mandatory_reason: '',
          enums: [],
        }));
        setEditableFields(fields);
        setEditableRelationships(draft.relationships || []);
        if (fields.length > 0) setSelectedModule(fields[0].module_name);
      }

      // If records exist or source is confirmed/ingested, fetch records
      if (data.records_count > 0 || data.status === 'semantic_confirmed' || data.status === 'ingested') {
        await fetchIngestedData(data.id);
      }

      // Determine step
      if (targetStep && targetStep >= 1 && targetStep <= 4) {
        setCurrentStep(targetStep);
      } else if (data.records_count > 0 || data.status === 'ingested' || data.status === 'semantic_confirmed') {
        setCurrentStep(4);
      } else if (data.status === 'understood') {
        setCurrentStep(3);
      } else if (data.status === 'structure_confirmed') {
        setCurrentStep(2);
      } else {
        setCurrentStep(1);
      }

      showSuccess(`Loaded "${data.name || `Source #${data.id}`}"`);
    } catch (err: any) {
      console.error('Error loading source:', err);
      setErrorBanner(err.message || 'Failed to load source');
    } finally {
      setLoadingDiscovery(false);
    }
  };

  // Rehydration on mount: check URL & localStorage
  useEffect(() => {
    fetchSourcesHistory();

    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      const sParam = params.get('sourceId');
      const stepParam = params.get('step');

      let targetId: number | null = null;
      let targetSt: number | undefined = undefined;

      if (sParam && !isNaN(Number(sParam))) {
        targetId = Number(sParam);
      } else {
        const stored = localStorage.getItem('schemabreakdown_source_id');
        if (stored && !isNaN(Number(stored))) {
          targetId = Number(stored);
        }
      }

      if (stepParam && !isNaN(Number(stepParam))) {
        targetSt = Number(stepParam);
      } else {
        const storedSt = localStorage.getItem('schemabreakdown_step');
        if (storedSt && !isNaN(Number(storedSt))) {
          targetSt = Number(storedSt);
        }
      }

      if (targetId) {
        loadExistingSource(targetId, targetSt);
      }
    }
  }, []);

  // Sync state changes with URL and localStorage
  useEffect(() => {
    if (typeof window !== 'undefined') {
      if (sourceId) {
        localStorage.setItem('schemabreakdown_source_id', String(sourceId));
        localStorage.setItem('schemabreakdown_step', String(currentStep));
        const url = new URL(window.location.href);
        url.searchParams.set('sourceId', String(sourceId));
        url.searchParams.set('step', String(currentStep));
        window.history.replaceState(null, '', url.toString());
      } else {
        localStorage.removeItem('schemabreakdown_source_id');
        localStorage.removeItem('schemabreakdown_step');
        const url = new URL(window.location.href);
        url.searchParams.delete('sourceId');
        url.searchParams.delete('step');
        window.history.replaceState(null, '', url.pathname);
      }
    }
  }, [sourceId, currentStep]);

  // Delete source from history
  const handleDeleteSource = async (sId: number, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!window.confirm(`Delete Source #${sId}? This will remove all related metadata and records.`)) {
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/${sId}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Failed to delete source');
      setHistorySources((prev) => prev.filter((s) => s.id !== sId));
      if (sourceId === sId) {
        handleReset();
      }
      showSuccess(`Source #${sId} deleted`);
    } catch (err: any) {
      setErrorBanner(err.message || 'Delete failed');
    }
  };

  // Update & Save metadata in-place
  const handleSaveMetadataUpdates = async () => {
    if (!sourceId) {
      setErrorBanner('No active source to update');
      return;
    }

    setSavingMetadata(true);
    setErrorBanner(null);

    const discMods = discovery?.modules || [];
    const moduleNames = Array.from(new Set(editableFields.map((f) => f.module_name)));
    const confirmedModules = moduleNames.map((modName) => {
      const discMod = discMods.find((m) => m.name === modName);
      return {
        module_name: modName,
        description: discMod?.source_object || `Entity module: ${modName}`,
      };
    });

    const payload = {
      modules: confirmedModules,
      fields: editableFields.map((f) => ({
        module_name: f.module_name,
        source_name: f.source_name,
        source_path: f.source_path || f.source_name,
        canonical_name: f.canonical_name,
        data_type: f.data_type,
        semantic_type: f.semantic_type,
        description: f.description,
        is_nullable: !f.is_mandatory,
      })),
      enums: editableFields.flatMap((f) =>
        f.enums.map((val) => ({
          module_name: f.module_name,
          field_name: f.source_name,
          value: val,
          description: null,
        }))
      ),
      mandatory_fields: editableFields
        .filter((f) => f.is_mandatory)
        .map((f) => ({
          module_name: f.module_name,
          field_name: f.source_name,
          reason: f.mandatory_reason || 'Verified required field',
        })),
      relationships: editableRelationships.map((r) => ({
        from_module: r.from_module,
        from_field: r.from_field,
        to_module: r.to_module,
        to_field: r.to_field,
        relationship_type: r.relationship_type || 'many_to_one',
        description: r.description || null,
      })),
    };

    try {
      const res = await fetch(`${API_BASE}/${sourceId}/update-metadata`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to update metadata');

      setSourceStatus('semantic_confirmed');
      showSuccess('Metadata and relationships updated in PostgreSQL without data loss!');
      fetchSourcesHistory();
    } catch (err: any) {
      setErrorBanner(`Update error: ${err.message}`);
    } finally {
      setSavingMetadata(false);
    }
  };

  // Dynamic Add Table
  const handleCreateNewTable = async () => {
    const tName = newTableName.trim();
    if (!tName) {
      setErrorBanner('Please enter a table name');
      return;
    }

    const existingTableNames = Array.from(new Set(editableFields.map((f) => f.module_name)));
    if (existingTableNames.includes(tName)) {
      setErrorBanner(`A table named "${tName}" already exists`);
      return;
    }

    const newCols = newTableFields
      .filter((f) => f.name.trim())
      .map((f) => ({
        source_name: f.name.trim(),
        canonical_name: f.name.trim().toLowerCase().replace(/[^a-z0-9]/g, '_'),
        data_type: f.data_type || 'string',
        semantic_type: f.data_type === 'integer' && f.is_mandatory ? 'identifier' : 'other',
        description: `Field: ${f.name.trim()}`,
        is_mandatory: f.is_mandatory,
        enums: [],
      }));

    if (newCols.length === 0) {
      newCols.push({
        source_name: 'id',
        canonical_name: 'id',
        data_type: 'integer',
        semantic_type: 'identifier',
        description: 'Primary key',
        is_mandatory: true,
        enums: [],
      });
    }

    if (sourceId && (sourceStatus === 'semantic_confirmed' || sourceStatus === 'ingested')) {
      try {
        const res = await fetch(`${API_BASE}/${sourceId}/add-table`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: tName,
            description: newTableDesc.trim() || `Table: ${tName}`,
            fields: newCols,
          }),
        });

        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Failed to insert table in database');

        setDiscovery((prev) => {
          if (!prev) return prev;
          const nextMod: DiscoveredModule = {
            id: data.result?.module_id,
            name: tName,
            source_object: tName,
            fields: newCols.map((c) => ({
              name: c.source_name,
              data_type: c.data_type,
              nullable: !c.is_mandatory,
            })),
            sample_records: [],
          };
          return {
            ...prev,
            modules: [...prev.modules, nextMod],
          };
        });

        const addedFields: EditableField[] = newCols.map((c) => ({
          module_name: tName,
          source_name: c.source_name,
          source_path: c.source_name,
          canonical_name: c.canonical_name,
          data_type: c.data_type,
          semantic_type: c.semantic_type,
          description: c.description,
          is_mandatory: c.is_mandatory,
          mandatory_reason: c.is_mandatory ? 'Primary / Required key' : '',
          enums: [],
        }));
        setEditableFields((prev) => [...prev, ...addedFields]);
        setSelectedModule(tName);
        setShowAddTableModal(false);
        setNewTableName('');
        setNewTableDesc('');
        setNewTableFields([
          { name: 'id', data_type: 'integer', is_mandatory: true },
          { name: 'name', data_type: 'string', is_mandatory: false },
        ]);
        showSuccess(`Table "${tName}" created and persisted in PostgreSQL!`);
        fetchSourcesHistory();
      } catch (err: any) {
        setErrorBanner(err.message || 'Failed to insert table');
      }
    } else {
      setDiscovery((prev) => {
        if (!prev) return prev;
        const nextMod: DiscoveredModule = {
          name: tName,
          source_object: tName,
          fields: newCols.map((c) => ({
            name: c.source_name,
            data_type: c.data_type,
            nullable: !c.is_mandatory,
          })),
          sample_records: [],
        };
        return {
          ...prev,
          modules: [...prev.modules, nextMod],
        };
      });

      const addedFields: EditableField[] = newCols.map((c) => ({
        module_name: tName,
        source_name: c.source_name,
        source_path: c.source_name,
        canonical_name: c.canonical_name,
        data_type: c.data_type,
        semantic_type: c.semantic_type,
        description: c.description,
        is_mandatory: c.is_mandatory,
        mandatory_reason: c.is_mandatory ? 'Primary / Required key' : '',
        enums: [],
      }));
      setEditableFields((prev) => [...prev, ...addedFields]);
      setSelectedModule(tName);
      setShowAddTableModal(false);
      setNewTableName('');
      setNewTableDesc('');
      setNewTableFields([
        { name: 'id', data_type: 'integer', is_mandatory: true },
        { name: 'name', data_type: 'string', is_mandatory: false },
      ]);
      showSuccess(`Table "${tName}" added to schema!`);
    }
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

  // Stage 2 data helpers
  const currentDiscoveredMod = discovery?.modules?.find((m) => m.name === selectedModule) || discovery?.modules?.[0];
  const discoveredFields = currentDiscoveredMod?.fields || [];
  const sampleRecords = currentDiscoveredMod?.sample_records || [];

  // Stage 3 data helpers
  const visibleEditableFields = editableFields.filter((f) => f.module_name === selectedModule);

  // Stage 4 data helpers: module filtering and dynamic columns
  const filteredRecords = records.filter((r) => {
    if (selectedRecordModule !== 'all') {
      const discMods = discovery?.modules || [];
      const targetMod = discMods.find((m) => m.name === selectedRecordModule);
      if (targetMod && targetMod.id !== undefined && r.moduleId !== targetMod.id) {
        return false;
      }
    }
    if (!recordsSearch.trim()) return true;
    return JSON.stringify(r.data).toLowerCase().includes(recordsSearch.toLowerCase());
  });

  // Determine dynamic columns based on selected module
  const targetModuleFields = selectedRecordModule !== 'all'
    ? (discovery?.modules?.find((m) => m.name === selectedRecordModule)?.fields?.map((f) => f.name) || [])
    : [];

  const dynamicColumns = targetModuleFields.length > 0
    ? targetModuleFields
    : Array.from(new Set(filteredRecords.flatMap((r) => Object.keys(r.data || {}))));

  return (
    <div
      className={`app-container app-container-with-bg ${styles.studio}`}
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '100vh',
        width: '100vw',
        overflow: 'hidden',
        backgroundColor: '#0A0A0A',
        color: '#f8fafc',
        fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
      }}
    >
      <BackgroundLayer />

      {/* ── TOP HEADER / WORKFLOW STEP INDICATOR ─────────────────────── */}
      <header
        className={styles.topbar}
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '12px 24px',
          borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
          background: 'rgba(10, 10, 10, 0.85)',
          backdropFilter: 'blur(20px)',
          zIndex: 20,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <button
            onClick={() => router.push('/')}
            style={{
              background: 'transparent',
              border: 'none',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              padding: 0,
            }}
          >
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

        {/* Center: 4-Stage Workflow Navigator (Exact Architecture Match) */}
        <div className={styles.workflow} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          {[
            { num: 1, label: '1. Source Ingestion' },
            { num: 2, label: '2. Human Confirmation 1' },
            { num: 3, label: '3. Human Confirmation 2' },
            { num: 4, label: '4. Persistence & GraphQL' },
          ].map((st, i) => {
            const isClickable =
              st.num === 1 ||
              (st.num === 2 && discovery !== null) ||
              (st.num === 3 && editableFields.length > 0) ||
              (st.num === 4 && (sourceStatus === 'ingested' || sourceStatus === 'semantic_confirmed'));

            return (
              <React.Fragment key={st.num}>
                <div
                  role={isClickable ? 'button' : undefined}
                  tabIndex={isClickable ? 0 : -1}
                  aria-current={currentStep === st.num ? 'step' : undefined}
                  aria-disabled={!isClickable}
                  onClick={() => {
                    if (st.num === 1) setCurrentStep(1);
                    if (st.num === 2 && discovery) setCurrentStep(2);
                    if (st.num === 3 && editableFields.length > 0) setCurrentStep(3);
                    if (st.num === 4 && (sourceStatus === 'ingested' || sourceStatus === 'semantic_confirmed')) setCurrentStep(4);
                  }}
                  onKeyDown={(event) => {
                    if (isClickable && (event.key === 'Enter' || event.key === ' ')) {
                      event.preventDefault();
                      if (st.num === 1) setCurrentStep(1);
                      if (st.num === 2 && discovery) setCurrentStep(2);
                      if (st.num === 3 && editableFields.length > 0) setCurrentStep(3);
                      if (st.num === 4 && (sourceStatus === 'ingested' || sourceStatus === 'semantic_confirmed')) setCurrentStep(4);
                    }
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
                    cursor: isClickable ? 'pointer' : 'default',
                    opacity: isClickable ? 1 : 0.4,
                    transition: 'all 0.15s ease',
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
                {i < 3 && <IconChevronRight size={13} color="#475569" />}
              </React.Fragment>
            );
          })}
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
              Source #{sourceId} • <span style={{ color: '#4ade80' }}>{sourceStatus}</span>
            </span>
          )}

          <button
            onClick={() => {
              setShowHistoryDrawer(true);
              fetchSourcesHistory();
            }}
            title="View upload history and switch sources"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '6px 12px',
              borderRadius: 6,
              background: showHistoryDrawer ? 'rgba(212, 175, 55, 0.25)' : 'rgba(255, 255, 255, 0.05)',
              border: showHistoryDrawer ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.15)',
              color: showHistoryDrawer ? '#f5c249' : '#f8fafc',
              fontSize: 11,
              fontWeight: 600,
              cursor: 'pointer',
              transition: 'all 0.15s ease',
            }}
          >
            <IconHistory size={14} color="#d4af37" />
            <span>History {historySources.length > 0 ? `(${historySources.length})` : ''}</span>
          </button>

          {sourceId && (currentStep === 3 || currentStep === 4) && (
            <button
              onClick={handleSaveMetadataUpdates}
              disabled={savingMetadata}
              title="Save metadata & relationship updates to database"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 5,
                padding: '6px 11px',
                borderRadius: 6,
                background: 'rgba(34, 197, 94, 0.15)',
                border: '1px solid rgba(34, 197, 94, 0.4)',
                color: '#4ade80',
                fontSize: 11,
                fontWeight: 600,
                cursor: savingMetadata ? 'not-allowed' : 'pointer',
              }}
            >
              <IconDeviceFloppy size={13} />
              <span>{savingMetadata ? 'Saving...' : 'Update & Save'}</span>
            </button>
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

      {/* ── SUCCESS BANNER ──────────────────────────────────────────── */}
      {successBanner && (
        <div
          style={{
            margin: '8px 24px 0 24px',
            padding: '8px 14px',
            borderRadius: 8,
            background: 'rgba(34, 197, 94, 0.15)',
            border: '1px solid rgba(34, 197, 94, 0.4)',
            color: '#86efac',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            fontSize: 12,
            zIndex: 30,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <IconCheck size={16} color="#4ade80" />
            <span>{successBanner}</span>
          </div>
          <button
            onClick={() => setSuccessBanner(null)}
            style={{ background: 'transparent', border: 'none', color: '#86efac', cursor: 'pointer' }}
          >
            <IconX size={14} />
          </button>
        </div>
      )}

      {/* ── MAIN WORKSPACE ─────────────────────────────────────────── */}
      <main
        className={styles.main}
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
            STAGE 1: SOURCE INGESTION (CSV, EXCEL, REST API)
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 1 && (
          <div
            className={styles.stageOne}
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
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 18 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div
                  style={{
                    padding: 8,
                    borderRadius: 8,
                    background: 'rgba(212, 175, 55, 0.15)',
                    color: '#d4af37',
                  }}
                >
                  {sourceMode === 'file' ? <IconUpload size={20} /> : <IconApi size={20} />}
                </div>
                <div>
                  <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#fff' }}>
                    Connect Data Source
                  </h2>
                  <span style={{ fontSize: 11, color: '#94a3b8' }}>
                    {sourceMode === 'file'
                      ? 'Upload a dataset to map its fields, types, and sample records'
                      : 'Connect a JSON API to map its response structure and records'}
                  </span>
                </div>
              </div>
            </div>

            {/* Source Mode Tabs */}
            <div
              className={styles.sourceTabs}
              style={{
                display: 'grid',
                gridTemplateColumns: '1fr 1fr',
                gap: 6,
                background: 'rgba(0, 0, 0, 0.4)',
                padding: 4,
                borderRadius: 10,
                border: '1px solid rgba(255, 255, 255, 0.1)',
                marginBottom: 16,
              }}
            >
              <button
                type="button"
                onClick={() => {
                  setSourceMode('file');
                  setErrorBanner(null);
                }}
                style={{
                  padding: '8px 12px',
                  borderRadius: 7,
                  border: 'none',
                  background: sourceMode === 'file' ? 'rgba(212, 175, 55, 0.2)' : 'transparent',
                  color: sourceMode === 'file' ? '#f5c249' : '#94a3b8',
                  fontWeight: sourceMode === 'file' ? 700 : 500,
                  fontSize: 12,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 6,
                  transition: 'all 0.15s ease',
                }}
              >
                <IconFileSpreadsheet size={15} />
                <span>Upload File (CSV / Excel)</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setSourceMode('api');
                  setErrorBanner(null);
                }}
                style={{
                  padding: '8px 12px',
                  borderRadius: 7,
                  border: 'none',
                  background: sourceMode === 'api' ? 'rgba(212, 175, 55, 0.2)' : 'transparent',
                  color: sourceMode === 'api' ? '#f5c249' : '#94a3b8',
                  fontWeight: sourceMode === 'api' ? 700 : 500,
                  fontSize: 12,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 6,
                  transition: 'all 0.15s ease',
                }}
              >
                <IconApi size={15} />
                <span>REST API Endpoint</span>
              </button>
            </div>

            {/* Source Name Input */}
            <div style={{ marginBottom: 14 }}>
              <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                Source Alias (Optional)
              </label>
              <input
                type="text"
                placeholder={sourceMode === 'file' ? 'e.g. Anime Dataset' : 'e.g. Products Service API'}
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

            {/* Mode-Specific Content */}
            {sourceMode === 'file' ? (
              <>
                {/* Dropzone */}
                <div
                  role="button"
                  tabIndex={0}
                  aria-label={file ? `Selected file: ${file.name}. Choose another file` : 'Choose a CSV or Excel file, or drop it here'}
                  className={styles.dropzone}
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  onDragOver={handleDrag}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      fileInputRef.current?.click();
                    }
                  }}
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
                        <span style={{ fontSize: 11, color: '#94a3b8' }}>CSV or Excel · up to 25 MB</span>
                      </>
                    )}
                  </div>
                </div>

                {/* File Action */}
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
                      <span>Discovering Schema & Modules...</span>
                    </>
                  ) : (
                    <>
                      <IconSparkles size={16} />
                      <span>Run Discovery Adapter</span>
                    </>
                  )}
                </button>
              </>
            ) : (
              <>
                {/* REST API Form */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 18 }}>
                  <div style={{ display: 'grid', gridTemplateColumns: '90px 1fr', gap: 10 }}>
                    <div>
                      <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                        Method
                      </label>
                      <select
                        value={apiMethod}
                        onChange={(e) => setApiMethod(e.target.value as 'GET' | 'POST')}
                        style={{
                          width: '100%',
                          background: 'rgba(0, 0, 0, 0.5)',
                          border: '1px solid rgba(255, 255, 255, 0.15)',
                          borderRadius: 8,
                          padding: '8px 10px',
                          color: '#f5c249',
                          fontWeight: 700,
                          fontSize: 12,
                          boxSizing: 'border-box',
                          outline: 'none',
                        }}
                      >
                        <option value="GET">GET</option>
                        <option value="POST">POST</option>
                      </select>
                    </div>

                    <div>
                      <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                        API Endpoint URL
                      </label>
                      <input
                        type="url"
                        placeholder="https://api.example.com/v1/records"
                        value={apiUrl}
                        onChange={(e) => setApiUrl(e.target.value)}
                        style={{
                          width: '100%',
                          background: 'rgba(0, 0, 0, 0.5)',
                          border: '1px solid rgba(255, 255, 255, 0.15)',
                          borderRadius: 8,
                          padding: '8px 10px',
                          color: '#fff',
                          fontSize: 12,
                          boxSizing: 'border-box',
                          outline: 'none',
                        }}
                      />
                    </div>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                      Data Path inside JSON (Optional)
                    </label>
                    <input
                      type="text"
                        placeholder="Auto-detects common envelopes · e.g. Output.data"
                      value={apiDataPath}
                      onChange={(e) => setApiDataPath(e.target.value)}
                      style={{
                        width: '100%',
                        background: 'rgba(0, 0, 0, 0.5)',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 8,
                        padding: '8px 10px',
                        color: '#fff',
                        fontSize: 12,
                        boxSizing: 'border-box',
                        outline: 'none',
                      }}
                    />
                  </div>

                  {/* Collapsible Headers / Body */}
                  <div style={{ marginTop: 2 }}>
                    <button
                      type="button"
                      onClick={() => setShowAdvancedApi(!showAdvancedApi)}
                      style={{
                        background: 'transparent',
                        border: 'none',
                        color: '#d4af37',
                        fontSize: 11,
                        cursor: 'pointer',
                        padding: 0,
                        display: 'flex',
                        alignItems: 'center',
                        gap: 4,
                      }}
                    >
                      <span>{showAdvancedApi ? '▼ Hide Request Headers & Body' : '▶ Show Request Headers & Body'}</span>
                    </button>

                    {showAdvancedApi && (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 10 }}>
                        <div>
                          <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                            Headers (JSON)
                          </label>
                          <textarea
                            rows={3}
                            placeholder='{"Authorization": "Bearer token", "Accept": "application/json"}'
                            value={apiHeaders}
                            onChange={(e) => setApiHeaders(e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 8,
                              padding: '8px 10px',
                              color: '#38bdf8',
                              fontFamily: 'monospace',
                              fontSize: 11,
                              boxSizing: 'border-box',
                              outline: 'none',
                            }}
                          />
                        </div>

                        {apiMethod === 'POST' && (
                          <div>
                            <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                              Request Body (JSON)
                            </label>
                            <textarea
                              rows={3}
                              placeholder='{"query": "data", "limit": 100}'
                              value={apiBody}
                              onChange={(e) => setApiBody(e.target.value)}
                              style={{
                                width: '100%',
                                background: 'rgba(0, 0, 0, 0.5)',
                                border: '1px solid rgba(255, 255, 255, 0.15)',
                                borderRadius: 8,
                                padding: '8px 10px',
                                color: '#38bdf8',
                                fontFamily: 'monospace',
                                fontSize: 11,
                                boxSizing: 'border-box',
                                outline: 'none',
                              }}
                            />
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* API Action */}
                <button
                  onClick={handleConnectAPI}
                  disabled={loadingDiscovery || !apiUrl.trim()}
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
                    cursor: loadingDiscovery || !apiUrl.trim() ? 'not-allowed' : 'pointer',
                    opacity: loadingDiscovery || !apiUrl.trim() ? 0.6 : 1,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: 8,
                  }}
                >
                  {loadingDiscovery ? (
                    <>
                      <IconRefresh size={16} className="animate-spin" />
                      <span>Connecting & Discovering API Schema...</span>
                    </>
                  ) : (
                    <>
                      <IconApi size={16} />
                      <span>Connect API & Run Discovery</span>
                    </>
                  )}
                </button>
              </>
            )}

            {/* Subtle Advanced Settings for User ID */}
            <div style={{ marginTop: 14, borderTop: '1px solid rgba(255, 255, 255, 0.08)', paddingTop: 10 }}>
              <button
                type="button"
                onClick={() => setShowConfig(!showConfig)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#64748b',
                  fontSize: 11,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  padding: 0,
                }}
              >
                <IconSettings size={12} />
                <span>Advanced Configuration (User ID: {userId})</span>
              </button>
              {showConfig && (
                <div style={{ marginTop: 8 }}>
                  <label style={{ display: 'block', fontSize: 10, textTransform: 'uppercase', color: '#94a3b8', marginBottom: 4 }}>
                    Database User ID
                  </label>
                  <input
                    type="text"
                    value={userId}
                    onChange={(e) => setUserId(e.target.value)}
                    style={{
                      width: 140,
                      background: 'rgba(0, 0, 0, 0.5)',
                      border: '1px solid rgba(255, 255, 255, 0.15)',
                      borderRadius: 6,
                      padding: '4px 8px',
                      color: '#fff',
                      fontSize: 11,
                    }}
                  />
                </div>
              )}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            STAGE 2: HUMAN CONFIRMATION 1 (REVIEW & CORRECT STRUCTURE)
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 2 && (
          <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 14 }}>
            {/* Header / Summary Bar */}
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
                  Human Confirmation 1: Discovered Structure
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
                  {discovery?.modules?.length || 0} Modules Discovered
                </span>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>
                  Source: <strong>{discovery?.source_name || sourceName}</strong> ({discovery?.source_type})
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <button
                  onClick={() => setCurrentStep(1)}
                  style={{
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'transparent',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    color: '#94a3b8',
                    fontSize: 11,
                    cursor: 'pointer',
                  }}
                >
                  Back to Source
                </button>

                <button
                  onClick={() => runSemanticAnalysis()}
                  disabled={loadingAnalysis}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '8px 18px',
                    borderRadius: 6,
                    background: loadingAnalysis
                      ? 'rgba(212, 175, 55, 0.3)'
                      : 'linear-gradient(135deg, #d4af37 0%, #f5c249 100%)',
                    border: 'none',
                    color: '#000',
                    fontSize: 12,
                    fontWeight: 700,
                    cursor: loadingAnalysis ? 'not-allowed' : 'pointer',
                    boxShadow: '0 0 16px rgba(212, 175, 55, 0.3)',
                  }}
                >
                  {loadingAnalysis ? (
                    <>
                      <IconRefresh size={14} className="animate-spin" />
                      <span>Running Semantic Agent...</span>
                    </>
                  ) : (
                    <>
                      <IconBrain size={14} />
                      <span>Confirm Structure & Run Semantic Agent ➔</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Module Tabs Navigation */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                overflowX: 'auto',
                paddingBottom: 4,
              }}
            >
              {(discovery?.modules || []).map((m) => (
                <div
                  key={m.name}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    borderRadius: 8,
                    border: selectedModule === m.name ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.1)',
                    background: selectedModule === m.name ? 'rgba(212, 175, 55, 0.2)' : 'rgba(255, 255, 255, 0.03)',
                  }}
                >
                  {editingModuleName === m.name ? (
                    <div style={{ display: 'flex', alignItems: 'center', padding: '3px 8px', gap: 4 }}>
                      <input
                        type="text"
                        value={newModuleNameInput}
                        onChange={(e) => setNewModuleNameInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') handleRenameDiscoveredModule(m.name, newModuleNameInput);
                          if (e.key === 'Escape') setEditingModuleName(null);
                        }}
                        style={{
                          background: 'rgba(0, 0, 0, 0.6)',
                          border: '1px solid #d4af37',
                          borderRadius: 4,
                          color: '#fff',
                          fontSize: 11,
                          padding: '2px 6px',
                          width: 100,
                          outline: 'none',
                        }}
                        autoFocus
                      />
                      <button
                        onClick={() => handleRenameDiscoveredModule(m.name, newModuleNameInput)}
                        style={{ background: 'transparent', border: 'none', color: '#4ade80', cursor: 'pointer', padding: 0 }}
                      >
                        <IconCheck size={12} />
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setSelectedModule(m.name)}
                      onDoubleClick={() => {
                        setEditingModuleName(m.name);
                        setNewModuleNameInput(m.name);
                      }}
                      title="Click to view, double click to rename module"
                      style={{
                        padding: '6px 14px',
                        background: 'transparent',
                        border: 'none',
                        color: selectedModule === m.name ? '#f5c249' : '#94a3b8',
                        fontSize: 12,
                        fontWeight: selectedModule === m.name ? 700 : 500,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                        whiteSpace: 'nowrap',
                      }}
                    >
                      <IconTable size={14} />
                      <span>{m.name}</span>
                      <span
                        style={{
                          fontSize: 10,
                          padding: '1px 5px',
                          borderRadius: 4,
                          background: 'rgba(0, 0, 0, 0.4)',
                        }}
                      >
                        {m.fields?.length || 0} fields
                      </span>
                    </button>
                  )}
                </div>
              ))}

              <button
                type="button"
                onClick={() => {
                  setNewTableName('');
                  setNewTableDesc('');
                  setNewTableFields([
                    { name: 'id', data_type: 'integer', is_mandatory: true },
                    { name: 'name', data_type: 'string', is_mandatory: false },
                  ]);
                  setShowAddTableModal(true);
                }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  padding: '6px 12px',
                  borderRadius: 8,
                  border: '1px dashed rgba(212, 175, 55, 0.4)',
                  background: 'rgba(212, 175, 55, 0.08)',
                  color: '#f5c249',
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: 'pointer',
                  flexShrink: 0,
                }}
              >
                <IconPlus size={13} />
                <span>Add Table</span>
              </button>
            </div>

            {/* Split View: Editable Discovered Fields & Raw Sample Records */}
            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr', gap: 14, flex: 1, minHeight: 0 }}>
              {/* Left Column: Editable Discovered Fields */}
              <div
                style={{
                  background: 'rgba(18, 18, 18, 0.75)',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  borderRadius: 12,
                  display: 'flex',
                  flexDirection: 'column',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    padding: '10px 14px',
                    borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                    background: 'rgba(255, 255, 255, 0.02)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: 12, fontWeight: 700, color: '#d4af37' }}>
                      Discovered Fields: {selectedModule}
                    </span>
                    <span style={{ fontSize: 11, color: '#94a3b8' }}>
                      (You can correct column names, types, or nullability)
                    </span>
                  </div>
                  <button
                    onClick={() => handleAddDiscoveredField(selectedModule)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 4,
                      padding: '4px 8px',
                      borderRadius: 4,
                      background: 'rgba(212, 175, 55, 0.15)',
                      border: '1px solid rgba(212, 175, 55, 0.3)',
                      color: '#f5c249',
                      fontSize: 11,
                      fontWeight: 600,
                      cursor: 'pointer',
                    }}
                  >
                    <IconPlus size={12} />
                    <span>Add Field</span>
                  </button>
                </div>

                <div style={{ flex: 1, overflowY: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, textAlign: 'left' }}>
                    <thead style={{ position: 'sticky', top: 0, background: '#171717', zIndex: 5 }}>
                      <tr style={{ borderBottom: '1px solid rgba(255, 255, 255, 0.1)', color: '#94a3b8' }}>
                        <th style={{ padding: '8px 12px', width: '32%' }}>Field Name</th>
                        <th style={{ padding: '8px 12px', width: '22%' }}>Detected Data Type</th>
                        <th style={{ padding: '8px 12px', width: '18%' }}>Nullability</th>
                        <th style={{ padding: '8px 12px', width: '22%' }}>Sample Values</th>
                        <th style={{ padding: '8px 12px', width: '6%', textAlign: 'center' }}></th>
                      </tr>
                    </thead>
                    <tbody>
                      {discoveredFields.map((f, fIdx) => (
                        <tr
                          key={fIdx}
                          style={{
                            borderBottom: '1px solid rgba(255, 255, 255, 0.04)',
                          }}
                        >
                          {/* Field Name Input */}
                          <td style={{ padding: '6px 12px' }}>
                            <input
                              type="text"
                              value={f.name}
                              onChange={(e) => handleDiscoveredFieldChange(selectedModule, fIdx, 'name', e.target.value)}
                              style={{
                                width: '100%',
                                background: 'rgba(0, 0, 0, 0.4)',
                                border: '1px solid rgba(255, 255, 255, 0.1)',
                                borderRadius: 5,
                                padding: '4px 6px',
                                color: '#fff',
                                fontWeight: 600,
                                fontFamily: 'monospace',
                                fontSize: 11,
                                outline: 'none',
                                boxSizing: 'border-box',
                              }}
                            />
                          </td>

                          {/* Data Type Dropdown */}
                          <td style={{ padding: '6px 12px' }}>
                            <select
                              value={f.data_type}
                              onChange={(e) => handleDiscoveredFieldChange(selectedModule, fIdx, 'data_type', e.target.value)}
                              style={{
                                width: '100%',
                                background: 'rgba(0, 0, 0, 0.4)',
                                border: '1px solid rgba(255, 255, 255, 0.1)',
                                borderRadius: 5,
                                padding: '4px 6px',
                                color: '#38bdf8',
                                fontSize: 11,
                                outline: 'none',
                              }}
                            >
                              {DATA_TYPES.map((dt) => (
                                <option key={dt} value={dt}>
                                  {dt}
                                </option>
                              ))}
                            </select>
                          </td>

                          {/* Nullable Toggle */}
                          <td style={{ padding: '6px 12px' }}>
                            <button
                              type="button"
                              onClick={() => handleDiscoveredFieldChange(selectedModule, fIdx, 'nullable', !f.nullable)}
                              style={{
                                padding: '3px 8px',
                                borderRadius: 4,
                                border: f.nullable ? '1px solid rgba(255, 255, 255, 0.15)' : '1px solid rgba(239, 68, 68, 0.3)',
                                background: f.nullable ? 'rgba(255, 255, 255, 0.05)' : 'rgba(239, 68, 68, 0.15)',
                                color: f.nullable ? '#94a3b8' : '#f87171',
                                fontSize: 10,
                                fontWeight: 700,
                                cursor: 'pointer',
                              }}
                            >
                              {f.nullable ? 'NULLABLE' : 'NOT NULL'}
                            </button>
                          </td>

                          {/* Sample Values */}
                          <td style={{ padding: '6px 12px' }}>
                            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                              {(f.sample_values || []).slice(0, 2).map((v: any, idx: number) => (
                                <span
                                  key={idx}
                                  style={{
                                    fontSize: 10,
                                    padding: '1px 5px',
                                    borderRadius: 3,
                                    background: 'rgba(255, 255, 255, 0.05)',
                                    color: '#cbd5e1',
                                    maxWidth: 90,
                                    overflow: 'hidden',
                                    textOverflow: 'ellipsis',
                                    whiteSpace: 'nowrap',
                                  }}
                                >
                                  {String(v)}
                                </span>
                              ))}
                            </div>
                          </td>

                          {/* Delete */}
                          <td style={{ padding: '6px 12px', textAlign: 'center' }}>
                            <button
                              type="button"
                              onClick={() => handleRemoveDiscoveredField(selectedModule, fIdx)}
                              style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer', padding: 2 }}
                              title="Delete column"
                            >
                              <IconTrash size={12} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Right Column: Sample Data Rows Preview */}
              <div
                style={{
                  background: 'rgba(18, 18, 18, 0.75)',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  borderRadius: 12,
                  display: 'flex',
                  flexDirection: 'column',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    padding: '10px 14px',
                    borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                    background: 'rgba(255, 255, 255, 0.02)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <span style={{ fontSize: 12, fontWeight: 700, color: '#4ade80' }}>
                    Raw Sample Records ({selectedModule})
                  </span>
                  <span style={{ fontSize: 11, color: '#94a3b8' }}>
                    {sampleRecords.length} records preview
                  </span>
                </div>

                <div style={{ flex: 1, overflowY: 'auto' }}>
                  {sampleRecords.length === 0 ? (
                    <div style={{ textAlign: 'center', padding: '40px 0', color: '#64748b', fontSize: 12 }}>
                      No sample records available for this module.
                    </div>
                  ) : (
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, textAlign: 'left' }}>
                      <thead style={{ position: 'sticky', top: 0, background: '#171717', zIndex: 5 }}>
                        <tr style={{ borderBottom: '1px solid rgba(255, 255, 255, 0.1)', color: '#94a3b8' }}>
                          {Object.keys(sampleRecords[0] || {}).map((col) => (
                            <th key={col} style={{ padding: '8px 12px', whiteSpace: 'nowrap' }}>
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {sampleRecords.slice(0, 15).map((row: any, rIdx: number) => (
                          <tr
                            key={rIdx}
                            style={{
                              borderBottom: '1px solid rgba(255, 255, 255, 0.04)',
                              background: rIdx % 2 === 0 ? 'transparent' : 'rgba(255, 255, 255, 0.02)',
                            }}
                          >
                            {Object.keys(sampleRecords[0] || {}).map((col) => (
                              <td
                                key={col}
                                style={{
                                  padding: '8px 12px',
                                  color: '#cbd5e1',
                                  whiteSpace: 'nowrap',
                                  maxWidth: 160,
                                  overflow: 'hidden',
                                  textOverflow: 'ellipsis',
                                }}
                              >
                                {String(row[col] ?? '')}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            STAGE 3: HUMAN CONFIRMATION 2 (AI SEMANTIC SCHEMA REVIEW & EDIT)
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 3 && (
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
                  Human Confirmation 2: Semantic Schema Review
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
                  {editableFields.length} Canonical Fields
                </span>
                <span
                  style={{
                    fontSize: 11,
                    padding: '3px 8px',
                    borderRadius: 999,
                    background: 'rgba(168, 85, 247, 0.15)',
                    color: '#c084fc',
                    border: '1px solid rgba(168, 85, 247, 0.3)',
                  }}
                >
                  {editableRelationships.length} Relationships
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <button
                  onClick={() => setCurrentStep(2)}
                  style={{
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'transparent',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    color: '#94a3b8',
                    fontSize: 11,
                    cursor: 'pointer',
                  }}
                >
                  Back to Discovery
                </button>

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
                  type="button"
                  onClick={handleSaveMetadataUpdates}
                  disabled={savingMetadata || editableFields.length === 0}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '8px 14px',
                    borderRadius: 6,
                    background: 'rgba(212, 175, 55, 0.15)',
                    border: '1px solid rgba(212, 175, 55, 0.4)',
                    color: '#f5c249',
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: savingMetadata || editableFields.length === 0 ? 'not-allowed' : 'pointer',
                  }}
                >
                  <IconDeviceFloppy size={14} />
                  <span>{savingMetadata ? 'Saving...' : 'Save Changes'}</span>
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
                      <span>Persisting to Database...</span>
                    </>
                  ) : (
                    <>
                      <IconCheck size={14} stroke={3} />
                      <span>Confirm & Save to Database ➔</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Module Tabs Navigation */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                overflowX: 'auto',
                paddingBottom: 4,
              }}
            >
              {Array.from(new Set(editableFields.map((f) => f.module_name))).map((mName) => (
                <button
                  key={mName}
                  onClick={() => setSelectedModule(mName)}
                  style={{
                    padding: '6px 14px',
                    borderRadius: 8,
                    border: selectedModule === mName ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.1)',
                    background: selectedModule === mName ? 'rgba(212, 175, 55, 0.2)' : 'rgba(255, 255, 255, 0.03)',
                    color: selectedModule === mName ? '#f5c249' : '#94a3b8',
                    fontSize: 12,
                    fontWeight: selectedModule === mName ? 700 : 500,
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    whiteSpace: 'nowrap',
                    transition: 'all 0.15s ease',
                  }}
                >
                  <IconTable size={14} />
                  <span>{mName}</span>
                  <span
                    style={{
                      fontSize: 10,
                      padding: '1px 5px',
                      borderRadius: 4,
                      background: 'rgba(0, 0, 0, 0.4)',
                    }}
                  >
                    {editableFields.filter((f) => f.module_name === mName).length}
                  </span>
                </button>
              ))}

              <button
                type="button"
                onClick={() => {
                  setNewTableName('');
                  setNewTableDesc('');
                  setNewTableFields([
                    { name: 'id', data_type: 'integer', is_mandatory: true },
                    { name: 'name', data_type: 'string', is_mandatory: false },
                  ]);
                  setShowAddTableModal(true);
                }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  padding: '6px 12px',
                  borderRadius: 8,
                  border: '1px dashed rgba(212, 175, 55, 0.4)',
                  background: 'rgba(212, 175, 55, 0.08)',
                  color: '#f5c249',
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: 'pointer',
                  flexShrink: 0,
                }}
              >
                <IconPlus size={13} />
                <span>Add Table</span>
              </button>
            </div>

            {/* Editable Fields Table for Active Module */}
            <div
              style={{
                flex: 1,
                overflowY: 'auto',
                background: 'rgba(18, 18, 18, 0.75)',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: 12,
                boxShadow: '0 8px 32px rgba(0, 0, 0, 0.4)',
              }}
            >
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: 12 }}>
                <thead style={{ position: 'sticky', top: 0, background: '#171717', zIndex: 10 }}>
                  <tr style={{ borderBottom: '1px solid rgba(212, 175, 55, 0.3)', color: '#d4af37' }}>
                    <th style={{ padding: '10px 12px', width: '16%' }}>Source Field</th>
                    <th style={{ padding: '10px 12px', width: '18%' }}>Canonical Name</th>
                    <th style={{ padding: '10px 12px', width: '12%' }}>Data Type</th>
                    <th style={{ padding: '10px 12px', width: '14%' }}>Semantic Type</th>
                    <th style={{ padding: '10px 12px', width: '10%' }}>Spine / Required</th>
                    <th style={{ padding: '10px 12px', width: '18%' }}>Categorical Enums</th>
                    <th style={{ padding: '10px 12px', width: '12%' }}>Description</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleEditableFields.map((field) => {
                    const globalIdx = editableFields.findIndex(
                      (f) => f.module_name === field.module_name && f.source_name === field.source_name
                    );

                    return (
                      <tr
                        key={`${field.module_name}.${field.source_name}`}
                        style={{
                          borderBottom: '1px solid rgba(255, 255, 255, 0.05)',
                        }}
                      >
                        {/* Source Field */}
                        <td style={{ padding: '10px 12px', fontFamily: 'monospace', color: '#fff', fontWeight: 600 }}>
                          {field.source_name}
                        </td>

                        {/* Canonical Name */}
                        <td style={{ padding: '10px 12px' }}>
                          <input
                            type="text"
                            value={field.canonical_name}
                            onChange={(e) => handleFieldChange(globalIdx, 'canonical_name', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 6,
                              padding: '5px 8px',
                              color: '#d4af37',
                              fontWeight: 600,
                              fontSize: 12,
                              outline: 'none',
                              boxSizing: 'border-box',
                            }}
                          />
                        </td>

                        {/* Data Type */}
                        <td style={{ padding: '10px 12px' }}>
                          <select
                            value={field.data_type}
                            onChange={(e) => handleFieldChange(globalIdx, 'data_type', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 6,
                              padding: '5px 8px',
                              color: '#fff',
                              fontSize: 12,
                              outline: 'none',
                            }}
                          >
                            {DATA_TYPES.map((dt) => (
                              <option key={dt} value={dt}>
                                {dt}
                              </option>
                            ))}
                          </select>
                        </td>

                        {/* Semantic Type */}
                        <td style={{ padding: '10px 12px' }}>
                          <select
                            value={field.semantic_type}
                            onChange={(e) => handleFieldChange(globalIdx, 'semantic_type', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.5)',
                              border: '1px solid rgba(255, 255, 255, 0.15)',
                              borderRadius: 6,
                              padding: '5px 8px',
                              color: '#38bdf8',
                              fontSize: 12,
                              outline: 'none',
                            }}
                          >
                            {SEMANTIC_TYPES.map((st) => (
                              <option key={st} value={st}>
                                {st}
                              </option>
                            ))}
                          </select>
                        </td>

                        {/* Mandatory / Required */}
                        <td style={{ padding: '10px 12px' }}>
                          <button
                            type="button"
                            onClick={() => handleFieldChange(globalIdx, 'is_mandatory', !field.is_mandatory)}
                            style={{
                              padding: '4px 8px',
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

                        {/* Enums */}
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
                                  onClick={() => handleRemoveEnum(globalIdx, enVal)}
                                />
                              </span>
                            ))}

                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                              <input
                                type="text"
                                placeholder="+ Add"
                                value={newEnumInputs[`${field.module_name}.${field.source_name}`] || ''}
                                onChange={(e) =>
                                  setNewEnumInputs((prev) => ({
                                    ...prev,
                                    [`${field.module_name}.${field.source_name}`]: e.target.value,
                                  }))
                                }
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') {
                                    e.preventDefault();
                                    handleAddEnum(globalIdx, `${field.module_name}.${field.source_name}`);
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
                            </div>
                          </div>
                        </td>

                        {/* Description */}
                        <td style={{ padding: '10px 12px' }}>
                          <input
                            type="text"
                            value={field.description}
                            onChange={(e) => handleFieldChange(globalIdx, 'description', e.target.value)}
                            style={{
                              width: '100%',
                              background: 'rgba(0, 0, 0, 0.4)',
                              border: '1px solid rgba(255, 255, 255, 0.1)',
                              borderRadius: 6,
                              padding: '5px 8px',
                              color: '#94a3b8',
                              fontSize: 11,
                              outline: 'none',
                            }}
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Cross-Module Relationships Panel */}
            <div
              style={{
                background: 'rgba(18, 18, 18, 0.75)',
                border: '1px solid rgba(168, 85, 247, 0.3)',
                borderRadius: 10,
                padding: 12,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <IconLayersLinked size={16} color="#c084fc" />
                  <span style={{ fontSize: 12, fontWeight: 700, color: '#c084fc' }}>
                    Cross-Module Foreign Key Relationships ({editableRelationships.length})
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setShowAddRel(!showAddRel)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                    padding: '3px 8px',
                    borderRadius: 4,
                    background: 'rgba(168, 85, 247, 0.2)',
                    border: '1px solid rgba(168, 85, 247, 0.4)',
                    color: '#e9d5ff',
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  <IconPlus size={12} />
                  <span>{showAddRel ? 'Cancel' : 'Add Relationship'}</span>
                </button>
              </div>

              {/* Add Relationship Form */}
              {showAddRel && (
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr 1fr 1fr 1fr auto',
                    gap: 8,
                    padding: 10,
                    marginBottom: 10,
                    background: 'rgba(0, 0, 0, 0.5)',
                    borderRadius: 8,
                    border: '1px solid rgba(168, 85, 247, 0.25)',
                    alignItems: 'center',
                  }}
                >
                  {/* From Module */}
                  <div>
                    <label style={{ display: 'block', fontSize: 9, color: '#94a3b8', marginBottom: 2 }}>From Module</label>
                    <select
                      value={newRelFromMod}
                      onChange={(e) => {
                        setNewRelFromMod(e.target.value);
                        setNewRelFromField('');
                      }}
                      style={{
                        width: '100%',
                        background: '#121212',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 4,
                        padding: '4px 6px',
                        color: '#f5c249',
                        fontSize: 11,
                      }}
                    >
                      <option value="">Select Module</option>
                      {Array.from(new Set(editableFields.map((f) => f.module_name))).map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </select>
                  </div>

                  {/* From Field */}
                  <div>
                    <label style={{ display: 'block', fontSize: 9, color: '#94a3b8', marginBottom: 2 }}>From Field</label>
                    <select
                      value={newRelFromField}
                      onChange={(e) => setNewRelFromField(e.target.value)}
                      style={{
                        width: '100%',
                        background: '#121212',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 4,
                        padding: '4px 6px',
                        color: '#fff',
                        fontSize: 11,
                      }}
                    >
                      <option value="">Select Field</option>
                      {editableFields
                        .filter((f) => f.module_name === newRelFromMod)
                        .map((f) => (
                          <option key={f.source_name} value={f.source_name}>{f.source_name}</option>
                        ))}
                    </select>
                  </div>

                  {/* To Module */}
                  <div>
                    <label style={{ display: 'block', fontSize: 9, color: '#94a3b8', marginBottom: 2 }}>To Module</label>
                    <select
                      value={newRelToMod}
                      onChange={(e) => {
                        setNewRelToMod(e.target.value);
                        setNewRelToField('');
                      }}
                      style={{
                        width: '100%',
                        background: '#121212',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 4,
                        padding: '4px 6px',
                        color: '#38bdf8',
                        fontSize: 11,
                      }}
                    >
                      <option value="">Select Module</option>
                      {Array.from(new Set(editableFields.map((f) => f.module_name))).map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </select>
                  </div>

                  {/* To Field */}
                  <div>
                    <label style={{ display: 'block', fontSize: 9, color: '#94a3b8', marginBottom: 2 }}>To Field</label>
                    <select
                      value={newRelToField}
                      onChange={(e) => setNewRelToField(e.target.value)}
                      style={{
                        width: '100%',
                        background: '#121212',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 4,
                        padding: '4px 6px',
                        color: '#fff',
                        fontSize: 11,
                      }}
                    >
                      <option value="">Select Field</option>
                      {editableFields
                        .filter((f) => f.module_name === newRelToMod)
                        .map((f) => (
                          <option key={f.source_name} value={f.source_name}>{f.source_name}</option>
                        ))}
                    </select>
                  </div>

                  {/* Rel Type */}
                  <div>
                    <label style={{ display: 'block', fontSize: 9, color: '#94a3b8', marginBottom: 2 }}>Type</label>
                    <select
                      value={newRelType}
                      onChange={(e) => setNewRelType(e.target.value)}
                      style={{
                        width: '100%',
                        background: '#121212',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 4,
                        padding: '4px 6px',
                        color: '#c084fc',
                        fontSize: 11,
                      }}
                    >
                      {RELATIONSHIP_TYPES.map((rt) => (
                        <option key={rt} value={rt}>{rt}</option>
                      ))}
                    </select>
                  </div>

                  {/* Add Button */}
                  <div style={{ paddingTop: 14 }}>
                    <button
                      type="button"
                      onClick={handleAddRelationship}
                      style={{
                        padding: '5px 12px',
                        borderRadius: 4,
                        background: '#a855f7',
                        border: 'none',
                        color: '#fff',
                        fontWeight: 700,
                        fontSize: 11,
                        cursor: 'pointer',
                      }}
                    >
                      Save
                    </button>
                  </div>
                </div>
              )}

              {/* Relationship List */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 110, overflowY: 'auto' }}>
                {editableRelationships.length === 0 ? (
                  <div style={{ color: '#64748b', fontSize: 11, padding: '4px 0' }}>
                    No relationships detected. Click &quot;Add Relationship&quot; above to link modules.
                  </div>
                ) : (
                  editableRelationships.map((rel, rIdx) => (
                    <div
                      key={rIdx}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '6px 10px',
                        borderRadius: 6,
                        background: 'rgba(0, 0, 0, 0.4)',
                        border: '1px solid rgba(255, 255, 255, 0.05)',
                        fontSize: 11,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span style={{ color: '#f5c249', fontWeight: 600 }}>
                          {rel.from_module}.{rel.from_field}
                        </span>
                        <span style={{ color: '#94a3b8' }}>➔</span>
                        <span style={{ color: '#38bdf8', fontWeight: 600 }}>
                          {rel.to_module}.{rel.to_field}
                        </span>
                        <span
                          style={{
                            fontSize: 9,
                            padding: '1px 5px',
                            borderRadius: 3,
                            background: 'rgba(168, 85, 247, 0.2)',
                            color: '#e9d5ff',
                          }}
                        >
                          {rel.relationship_type}
                        </span>
                        {rel.description && (
                          <span style={{ color: '#64748b', fontSize: 10 }}>• {rel.description}</span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRemoveRelationship(rIdx)}
                        style={{
                          background: 'transparent',
                          border: 'none',
                          color: '#ef4444',
                          cursor: 'pointer',
                          padding: 2,
                        }}
                      >
                        <IconTrash size={13} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            STAGE 4: DATA PERSISTENCE & GRAPHQL QUERY LAYER
           ══════════════════════════════════════════════════════════════ */}
        {currentStep === 4 && (
          <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 12, minHeight: 0 }}>
            {/* Top Toolbar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '10px 18px',
                borderRadius: 10,
                background: '#141414',
                border: '1px solid rgba(212, 175, 55, 0.25)',
                flexShrink: 0,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                {/* View Switcher Tabs */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    background: 'rgba(0, 0, 0, 0.5)',
                    padding: 3,
                    borderRadius: 8,
                    border: '1px solid rgba(255, 255, 255, 0.1)',
                  }}
                >
                  <button
                    type="button"
                    onClick={() => setStage4View('records')}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      padding: '6px 12px',
                      borderRadius: 6,
                      border: 'none',
                      background: stage4View === 'records' ? 'rgba(212, 175, 55, 0.2)' : 'transparent',
                      color: stage4View === 'records' ? '#f5c249' : '#94a3b8',
                      fontWeight: stage4View === 'records' ? 700 : 500,
                      fontSize: 12,
                      cursor: 'pointer',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <IconTable size={14} />
                    <span>Records Explorer</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setStage4View('graphql')}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      padding: '6px 12px',
                      borderRadius: 6,
                      border: 'none',
                      background: stage4View === 'graphql' ? 'rgba(212, 175, 55, 0.2)' : 'transparent',
                      color: stage4View === 'graphql' ? '#f5c249' : '#94a3b8',
                      fontWeight: stage4View === 'graphql' ? 700 : 500,
                      fontSize: 12,
                      cursor: 'pointer',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <IconCode size={14} />
                    <span>GraphQL Studio</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setStage4View('schema')}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      padding: '6px 12px',
                      borderRadius: 6,
                      border: 'none',
                      background: stage4View === 'schema' ? 'rgba(212, 175, 55, 0.2)' : 'transparent',
                      color: stage4View === 'schema' ? '#f5c249' : '#94a3b8',
                      fontWeight: stage4View === 'schema' ? 700 : 500,
                      fontSize: 12,
                      cursor: 'pointer',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <IconLayersLinked size={14} />
                    <span>Schema & Relations</span>
                  </button>
                </div>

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
                  {recordsCount} Records Ingested
                </span>
                {discovery?.modules && (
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
                    {discovery.modules.length} Modules Persisted
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                {stage4View === 'records' && (
                  <div style={{ position: 'relative', width: 200 }}>
                    <IconSearch
                      size={13}
                      style={{ position: 'absolute', left: 8, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8' }}
                    />
                    <input
                      type="text"
                      placeholder="Search records..."
                      value={recordsSearch}
                      onChange={(e) => setRecordsSearch(e.target.value)}
                      style={{
                        width: '100%',
                        background: 'rgba(0, 0, 0, 0.5)',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        borderRadius: 6,
                        padding: '5px 8px 5px 26px',
                        color: '#fff',
                        fontSize: 11,
                        outline: 'none',
                        boxSizing: 'border-box',
                      }}
                    />
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => {
                    setNewTableName('');
                    setNewTableDesc('');
                    setNewTableFields([
                      { name: 'id', data_type: 'integer', is_mandatory: true },
                      { name: 'name', data_type: 'string', is_mandatory: false },
                    ]);
                    setShowAddTableModal(true);
                  }}
                  title="Insert a new table into this existing schema"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 5,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'rgba(212, 175, 55, 0.12)',
                    border: '1px solid rgba(212, 175, 55, 0.35)',
                    color: '#f5c249',
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  <IconPlus size={13} />
                  <span>Add Table</span>
                </button>

                <button
                  type="button"
                  onClick={handleSaveMetadataUpdates}
                  disabled={savingMetadata}
                  title="Save schema, field, and relationship modifications to database"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 5,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'rgba(34, 197, 94, 0.15)',
                    border: '1px solid rgba(34, 197, 94, 0.4)',
                    color: '#4ade80',
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: savingMetadata ? 'not-allowed' : 'pointer',
                  }}
                >
                  <IconDeviceFloppy size={13} />
                  <span>{savingMetadata ? 'Saving...' : 'Save Updates'}</span>
                </button>

                {/* Re-ingest button */}
                <button
                  onClick={() => handleIngestRecords()}
                  disabled={loadingIngest}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '6px 12px',
                    borderRadius: 6,
                    background: 'transparent',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    color: '#94a3b8',
                    fontSize: 11,
                    cursor: loadingIngest ? 'not-allowed' : 'pointer',
                  }}
                >
                  <IconRefresh size={13} className={loadingIngest ? 'animate-spin' : ''} />
                  <span>{loadingIngest ? 'Re-ingesting...' : 'Re-ingest'}</span>
                </button>
              </div>
            </div>

            {/* VIEW 1: RECORDS EXPLORER */}
            {stage4View === 'records' && (
              <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, gap: 10 }}>
                {/* Module Switcher Tabs for Ingested Records */}
                {discovery?.modules && discovery.modules.length > 1 && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, overflowX: 'auto', flexShrink: 0, paddingBottom: 2 }}>
                    <button
                      type="button"
                      onClick={() => setSelectedRecordModule('all')}
                      style={{
                        padding: '5px 12px',
                        borderRadius: 6,
                        border: selectedRecordModule === 'all' ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.1)',
                        background: selectedRecordModule === 'all' ? 'rgba(212, 175, 55, 0.2)' : 'rgba(255, 255, 255, 0.03)',
                        color: selectedRecordModule === 'all' ? '#f5c249' : '#94a3b8',
                        fontSize: 11,
                        fontWeight: selectedRecordModule === 'all' ? 700 : 500,
                        cursor: 'pointer',
                      }}
                    >
                      All Modules ({records.length})
                    </button>
                    {discovery.modules.map((m) => {
                      const modRecordCount = records.filter((r) => r.moduleId === (m as any).id).length;
                      return (
                        <button
                          key={m.name}
                          type="button"
                          onClick={() => setSelectedRecordModule(m.name)}
                          style={{
                            padding: '5px 12px',
                            borderRadius: 6,
                            border: selectedRecordModule === m.name ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.1)',
                            background: selectedRecordModule === m.name ? 'rgba(212, 175, 55, 0.2)' : 'rgba(255, 255, 255, 0.03)',
                            color: selectedRecordModule === m.name ? '#f5c249' : '#94a3b8',
                            fontSize: 11,
                            fontWeight: selectedRecordModule === m.name ? 700 : 500,
                            cursor: 'pointer',
                          }}
                        >
                          {m.name} {modRecordCount > 0 ? `(${modRecordCount})` : ''}
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Ingested Records Table */}
                <div
                  style={{
                    flex: 1,
                    minHeight: 0,
                    overflowY: 'auto',
                    background: '#121212',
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
                      <thead style={{ position: 'sticky', top: 0, background: '#171717', zIndex: 10 }}>
                        <tr style={{ borderBottom: '1px solid rgba(212, 175, 55, 0.3)', color: '#d4af37' }}>
                          <th style={{ padding: '8px 12px', width: 60 }}># ID</th>
                          <th style={{ padding: '8px 12px', width: 90 }}>Module ID</th>
                          {dynamicColumns.map((col) => (
                            <th key={col} style={{ padding: '8px 12px', color: '#fff', whiteSpace: 'nowrap' }}>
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
                            <td style={{ padding: '8px 12px', color: '#38bdf8', fontFamily: 'monospace' }}>
                              {r.moduleId}
                            </td>
                            {dynamicColumns.map((col) => (
                              <td key={col} style={{ padding: '8px 12px', color: '#f1f5f9', whiteSpace: 'nowrap' }}>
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

            {/* VIEW 2: GRAPHQL STUDIO & PLAYGROUND */}
            {stage4View === 'graphql' && (
              <div
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  flex: 1,
                  minHeight: 0,
                  gap: 10,
                  background: '#121212',
                  border: '1px solid rgba(212, 175, 55, 0.25)',
                  borderRadius: 12,
                  padding: 16,
                  overflow: 'hidden',
                }}
              >
                {/* Presets and Guidance */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: 8,
                    flexShrink: 0,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontSize: 11, textTransform: 'uppercase', color: '#94a3b8', fontWeight: 600 }}>Presets:</span>
                    <button
                      type="button"
                      onClick={() =>
                        setGraphqlQuery(`query {
  dataRecords(sourceId: ${sourceId || 0}, limit: 20) {
    totalCount
    items {
      id
      sourceId
      moduleId
      userId
      data
    }
  }
}`)
                      }
                      style={{
                        padding: '4px 10px',
                        borderRadius: 5,
                        background: 'rgba(212, 175, 55, 0.15)',
                        border: '1px solid rgba(212, 175, 55, 0.3)',
                        color: '#f5c249',
                        fontSize: 11,
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      Ingested Records
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setGraphqlQuery(`query {
  source(id: ${sourceId || 0}) {
    id
    name
    status
    modules {
      id
      name
      fields {
        sourceName
        canonicalName
        dataType
        semanticType
        enums { value }
      }
    }
  }
}`)
                      }
                      style={{
                        padding: '4px 10px',
                        borderRadius: 5,
                        background: 'rgba(56, 189, 248, 0.15)',
                        border: '1px solid rgba(56, 189, 248, 0.3)',
                        color: '#38bdf8',
                        fontSize: 11,
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      Modules & Fields
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setGraphqlQuery(`query {
  source(id: ${sourceId || 0}) {
    id
    name
    relationships {
      relationshipType
      fromField { moduleName canonicalName }
      toField { moduleName canonicalName }
    }
  }
}`)
                      }
                      style={{
                        padding: '4px 10px',
                        borderRadius: 5,
                        background: 'rgba(168, 85, 247, 0.15)',
                        border: '1px solid rgba(168, 85, 247, 0.3)',
                        color: '#c084fc',
                        fontSize: 11,
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      Relationships
                    </button>
                  </div>

                  <span style={{ fontSize: 11, color: '#eab308' }}>
                    💡 Tip: &quot;data&quot; is a dynamic JSON scalar — query it directly as &quot;data&quot; without subfield braces.
                  </span>
                </div>

                {/* Editor Split View */}
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr',
                    gap: 12,
                    flex: 1,
                    minHeight: 0,
                    overflow: 'hidden',
                  }}
                >
                  {/* Left Column: Query Editor */}
                  <div
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      height: '100%',
                      minHeight: 0,
                      background: '#0a0a0a',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: 8,
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '8px 12px',
                        borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                        background: '#111',
                        flexShrink: 0,
                      }}
                    >
                      <span style={{ fontSize: 11, textTransform: 'uppercase', color: '#94a3b8', fontWeight: 700 }}>
                        GraphQL Query Editor
                      </span>
                      <button
                        onClick={handleRunGraphQL}
                        disabled={graphqlLoading || !graphqlQuery.trim()}
                        style={{
                          padding: '4px 12px',
                          borderRadius: 5,
                          background: 'linear-gradient(135deg, #d4af37, #f5c249)',
                          border: 'none',
                          color: '#000',
                          fontSize: 11,
                          fontWeight: 700,
                          cursor: graphqlLoading || !graphqlQuery.trim() ? 'not-allowed' : 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                          opacity: graphqlLoading || !graphqlQuery.trim() ? 0.6 : 1,
                        }}
                      >
                        <IconPlayerPlay size={12} fill="#000" />
                        <span>{graphqlLoading ? 'Executing...' : 'Execute (Ctrl+Enter)'}</span>
                      </button>
                    </div>
                    <textarea
                      value={graphqlQuery}
                      onChange={(e) => setGraphqlQuery(e.target.value)}
                      onKeyDown={(e) => {
                        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                          e.preventDefault();
                          handleRunGraphQL();
                        }
                      }}
                      placeholder="# Enter your GraphQL query here..."
                      style={{
                        flex: 1,
                        minHeight: 0,
                        width: '100%',
                        background: '#0a0a0a',
                        border: 'none',
                        color: '#f8fafc',
                        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
                        fontSize: 12,
                        lineHeight: 1.6,
                        padding: 12,
                        outline: 'none',
                        resize: 'none',
                        boxSizing: 'border-box',
                      }}
                    />
                  </div>

                  {/* Right Column: Query Response */}
                  <div
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      height: '100%',
                      minHeight: 0,
                      background: '#080808',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: 8,
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '8px 12px',
                        borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                        background: '#111',
                        flexShrink: 0,
                      }}
                    >
                      <span style={{ fontSize: 11, textTransform: 'uppercase', color: '#94a3b8', fontWeight: 700 }}>
                        Response JSON
                      </span>
                      {graphqlResult && (
                        <button
                          type="button"
                          onClick={() => navigator.clipboard.writeText(graphqlResult)}
                          style={{
                            background: 'transparent',
                            border: '1px solid rgba(255, 255, 255, 0.15)',
                            borderRadius: 4,
                            color: '#94a3b8',
                            fontSize: 10,
                            padding: '2px 6px',
                            cursor: 'pointer',
                          }}
                        >
                          Copy JSON
                        </button>
                      )}
                    </div>
                    <pre
                      style={{
                        margin: 0,
                        flex: 1,
                        minHeight: 0,
                        background: '#080808',
                        color: '#38bdf8',
                        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
                        fontSize: 11,
                        lineHeight: 1.5,
                        padding: 12,
                        overflowY: 'auto',
                        overflowX: 'auto',
                        whiteSpace: 'pre',
                        boxSizing: 'border-box',
                      }}
                    >
                      {graphqlResult || '// Click "Execute" or press Ctrl+Enter to run GraphQL query'}
                    </pre>
                  </div>
                </div>
              </div>
            )}

            {/* VIEW 3: SCHEMA & RELATIONS EDITOR */}
            {stage4View === 'schema' && (
              <div
                style={{
                  flex: 1,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 12,
                  minHeight: 0,
                  background: '#0d0d0d',
                  borderRadius: 10,
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  padding: 16,
                  overflow: 'hidden',
                }}
              >
                {/* Subheader Toolbar */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    paddingBottom: 10,
                    borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
                    flexShrink: 0,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#f5c249' }}>
                      Live Schema & Ontology Editor
                    </span>
                    <span style={{ fontSize: 11, color: '#94a3b8' }}>
                      Edit table columns, data types, required flags, and cross-module relationships anytime. Changes persist safely to PostgreSQL.
                    </span>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <button
                      type="button"
                      onClick={() => {
                        setNewTableName('');
                        setNewTableDesc('');
                        setNewTableFields([
                          { name: 'id', data_type: 'integer', is_mandatory: true },
                          { name: 'name', data_type: 'string', is_mandatory: false },
                        ]);
                        setShowAddTableModal(true);
                      }}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 5,
                        padding: '6px 12px',
                        borderRadius: 6,
                        background: 'rgba(212, 175, 55, 0.15)',
                        border: '1px solid rgba(212, 175, 55, 0.4)',
                        color: '#f5c249',
                        fontSize: 11,
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      <IconPlus size={13} />
                      <span>Add New Table</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleSaveMetadataUpdates}
                      disabled={savingMetadata}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                        padding: '7px 16px',
                        borderRadius: 6,
                        background: savingMetadata
                          ? 'rgba(34, 197, 94, 0.3)'
                          : 'linear-gradient(135deg, #22c55e 0%, #16a34a 100%)',
                        border: 'none',
                        color: '#000',
                        fontSize: 12,
                        fontWeight: 700,
                        cursor: savingMetadata ? 'not-allowed' : 'pointer',
                        boxShadow: '0 0 12px rgba(34, 197, 94, 0.3)',
                      }}
                    >
                      <IconDeviceFloppy size={14} />
                      <span>{savingMetadata ? 'Saving Changes...' : 'Save & Persist Updates'}</span>
                    </button>
                  </div>
                </div>

                {/* Table / Module Selector Tabs */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    overflowX: 'auto',
                    paddingBottom: 4,
                    flexShrink: 0,
                  }}
                >
                  {Array.from(new Set(editableFields.map((f) => f.module_name))).map((modName) => {
                    const count = editableFields.filter((f) => f.module_name === modName).length;
                    const isSelected = (selectedModule || editableFields[0]?.module_name) === modName;
                    return (
                      <button
                        key={modName}
                        type="button"
                        onClick={() => setSelectedModule(modName)}
                        style={{
                          padding: '6px 12px',
                          borderRadius: 6,
                          background: isSelected ? 'rgba(212, 175, 55, 0.2)' : 'rgba(255, 255, 255, 0.04)',
                          border: isSelected ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.1)',
                          color: isSelected ? '#f5c249' : '#94a3b8',
                          fontSize: 12,
                          fontWeight: isSelected ? 700 : 500,
                          cursor: 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                          flexShrink: 0,
                        }}
                      >
                        <IconTable size={13} />
                        <span>{modName}</span>
                        <span
                          style={{
                            fontSize: 10,
                            background: 'rgba(0,0,0,0.4)',
                            padding: '1px 6px',
                            borderRadius: 999,
                            color: isSelected ? '#d4af37' : '#64748b',
                          }}
                        >
                          {count}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {/* Split Editor: Left Columns, Right Relationships */}
                <div style={{ flex: 1, display: 'flex', gap: 14, minHeight: 0 }}>
                  {/* Left: Columns for selected module */}
                  <div
                    style={{
                      flex: 3,
                      display: 'flex',
                      flexDirection: 'column',
                      background: '#121212',
                      borderRadius: 8,
                      border: '1px solid rgba(255, 255, 255, 0.08)',
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '10px 14px',
                        borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
                        background: '#171717',
                      }}
                    >
                      <span style={{ fontSize: 12, fontWeight: 700, color: '#fff' }}>
                        Columns for Table: <span style={{ color: '#d4af37' }}>{selectedModule || editableFields[0]?.module_name}</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          const currentMod = selectedModule || editableFields[0]?.module_name || 'table_1';
                          const modFieldsCount = editableFields.filter((f) => f.module_name === currentMod).length;
                          const newFld: EditableField = {
                            module_name: currentMod,
                            source_name: `col_${modFieldsCount + 1}`,
                            source_path: `col_${modFieldsCount + 1}`,
                            canonical_name: `col_${modFieldsCount + 1}`,
                            data_type: 'string',
                            semantic_type: 'other',
                            description: '',
                            is_mandatory: false,
                            mandatory_reason: '',
                            enums: [],
                          };
                          setEditableFields((prev) => [...prev, newFld]);
                        }}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 4,
                          background: 'transparent',
                          border: '1px solid rgba(212, 175, 55, 0.3)',
                          color: '#d4af37',
                          fontSize: 11,
                          borderRadius: 4,
                          padding: '3px 8px',
                          cursor: 'pointer',
                        }}
                      >
                        <IconPlus size={12} />
                        <span>Add Column</span>
                      </button>
                    </div>

                    {/* Scrollable table of columns */}
                    <div style={{ flex: 1, overflowY: 'auto', padding: 10 }}>
                      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11 }}>
                        <thead>
                          <tr style={{ color: '#94a3b8', borderBottom: '1px solid rgba(255, 255, 255, 0.1)', textAlign: 'left' }}>
                            <th style={{ padding: '6px 8px' }}>Column</th>
                            <th style={{ padding: '6px 8px' }}>Canonical</th>
                            <th style={{ padding: '6px 8px' }}>Data Type</th>
                            <th style={{ padding: '6px 8px' }}>Semantic Type</th>
                            <th style={{ padding: '6px 8px' }}>Required</th>
                            <th style={{ padding: '6px 8px' }}>Enums</th>
                            <th style={{ padding: '6px 8px', width: 30 }}></th>
                          </tr>
                        </thead>
                        <tbody>
                          {editableFields
                            .map((fld, globalIdx) => ({ fld, globalIdx }))
                            .filter(({ fld }) => fld.module_name === (selectedModule || editableFields[0]?.module_name))
                            .map(({ fld, globalIdx }) => (
                              <tr key={globalIdx} style={{ borderBottom: '1px solid rgba(255, 255, 255, 0.04)' }}>
                                <td style={{ padding: '6px 8px', color: '#fff', fontWeight: 600 }}>
                                  <input
                                    type="text"
                                    value={fld.source_name}
                                    onChange={(e) => handleFieldChange(globalIdx, 'source_name', e.target.value)}
                                    style={{
                                      background: 'transparent',
                                      border: '1px solid rgba(255, 255, 255, 0.1)',
                                      borderRadius: 4,
                                      padding: '3px 6px',
                                      color: '#fff',
                                      fontSize: 11,
                                      width: 100,
                                    }}
                                  />
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <input
                                    type="text"
                                    value={fld.canonical_name}
                                    onChange={(e) => handleFieldChange(globalIdx, 'canonical_name', e.target.value)}
                                    style={{
                                      background: 'transparent',
                                      border: '1px solid rgba(255, 255, 255, 0.1)',
                                      borderRadius: 4,
                                      padding: '3px 6px',
                                      color: '#38bdf8',
                                      fontSize: 11,
                                      width: 100,
                                    }}
                                  />
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <select
                                    value={fld.data_type}
                                    onChange={(e) => handleFieldChange(globalIdx, 'data_type', e.target.value)}
                                    style={{
                                      background: '#181818',
                                      border: '1px solid rgba(255, 255, 255, 0.15)',
                                      borderRadius: 4,
                                      padding: '3px 5px',
                                      color: '#f5c249',
                                      fontSize: 11,
                                    }}
                                  >
                                    {DATA_TYPES.map((dt) => (
                                      <option key={dt} value={dt}>{dt}</option>
                                    ))}
                                  </select>
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <select
                                    value={fld.semantic_type}
                                    onChange={(e) => handleFieldChange(globalIdx, 'semantic_type', e.target.value)}
                                    style={{
                                      background: '#181818',
                                      border: '1px solid rgba(255, 255, 255, 0.15)',
                                      borderRadius: 4,
                                      padding: '3px 5px',
                                      color: '#c084fc',
                                      fontSize: 11,
                                    }}
                                  >
                                    {SEMANTIC_TYPES.map((st) => (
                                      <option key={st} value={st}>{st}</option>
                                    ))}
                                  </select>
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <input
                                    type="checkbox"
                                    checked={fld.is_mandatory}
                                    onChange={(e) => handleFieldChange(globalIdx, 'is_mandatory', e.target.checked)}
                                  />
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}>
                                    {fld.enums.map((enVal) => (
                                      <span
                                        key={enVal}
                                        style={{
                                          fontSize: 9,
                                          background: 'rgba(212, 175, 55, 0.15)',
                                          border: '1px solid rgba(212, 175, 55, 0.3)',
                                          color: '#d4af37',
                                          padding: '1px 5px',
                                          borderRadius: 3,
                                          display: 'inline-flex',
                                          alignItems: 'center',
                                          gap: 3,
                                        }}
                                      >
                                        {enVal}
                                        <button
                                          type="button"
                                          onClick={() => handleRemoveEnum(globalIdx, enVal)}
                                          style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer', padding: 0 }}
                                        >
                                          ×
                                        </button>
                                      </span>
                                    ))}
                                    <input
                                      type="text"
                                      placeholder="+ enum"
                                      value={newEnumInputs[`${fld.module_name}.${fld.source_name}`] || ''}
                                      onChange={(e) =>
                                        setNewEnumInputs((prev) => ({
                                          ...prev,
                                          [`${fld.module_name}.${fld.source_name}`]: e.target.value,
                                        }))
                                      }
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') {
                                          handleAddEnum(globalIdx, `${fld.module_name}.${fld.source_name}`);
                                        }
                                      }}
                                      style={{
                                        width: 48,
                                        background: 'transparent',
                                        border: '1px dashed rgba(255, 255, 255, 0.2)',
                                        borderRadius: 3,
                                        padding: '1px 4px',
                                        color: '#fff',
                                        fontSize: 9,
                                      }}
                                    />
                                  </div>
                                </td>
                                <td style={{ padding: '6px 8px' }}>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setEditableFields((prev) => prev.filter((_, i) => i !== globalIdx))
                                    }
                                    title="Delete column"
                                    style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer' }}
                                  >
                                    <IconTrash size={12} />
                                  </button>
                                </td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Right: Cross-module Relationships */}
                  <div
                    style={{
                      flex: 2,
                      display: 'flex',
                      flexDirection: 'column',
                      background: '#121212',
                      borderRadius: 8,
                      border: '1px solid rgba(255, 255, 255, 0.08)',
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '10px 14px',
                        borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
                        background: '#171717',
                      }}
                    >
                      <span style={{ fontSize: 12, fontWeight: 700, color: '#fff' }}>
                        Cross-Module Relationships ({editableRelationships.length})
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowAddRel(!showAddRel)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 4,
                          background: 'transparent',
                          border: '1px solid rgba(168, 85, 247, 0.3)',
                          color: '#c084fc',
                          fontSize: 11,
                          borderRadius: 4,
                          padding: '3px 8px',
                          cursor: 'pointer',
                        }}
                      >
                        <IconPlus size={12} />
                        <span>{showAddRel ? 'Close' : 'Add Link'}</span>
                      </button>
                    </div>

                    {/* Inline Add Rel form if toggled */}
                    {showAddRel && (
                      <div style={{ padding: 10, background: '#191919', borderBottom: '1px solid rgba(255, 255, 255, 0.08)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                          <div>
                            <label style={{ fontSize: 9, color: '#94a3b8' }}>From Table</label>
                            <select
                              value={newRelFromMod}
                              onChange={(e) => {
                                setNewRelFromMod(e.target.value);
                                setNewRelFromField('');
                              }}
                              style={{ width: '100%', background: '#121212', border: '1px solid rgba(255,255,255,0.15)', color: '#fff', fontSize: 10, borderRadius: 4, padding: 3 }}
                            >
                              <option value="">Select</option>
                              {Array.from(new Set(editableFields.map((f) => f.module_name))).map((m) => (
                                <option key={m} value={m}>{m}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label style={{ fontSize: 9, color: '#94a3b8' }}>From Field</label>
                            <select
                              value={newRelFromField}
                              onChange={(e) => setNewRelFromField(e.target.value)}
                              style={{ width: '100%', background: '#121212', border: '1px solid rgba(255,255,255,0.15)', color: '#fff', fontSize: 10, borderRadius: 4, padding: 3 }}
                            >
                              <option value="">Select</option>
                              {editableFields.filter((f) => f.module_name === newRelFromMod).map((f) => (
                                <option key={f.source_name} value={f.source_name}>{f.source_name}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label style={{ fontSize: 9, color: '#94a3b8' }}>To Table</label>
                            <select
                              value={newRelToMod}
                              onChange={(e) => {
                                setNewRelToMod(e.target.value);
                                setNewRelToField('');
                              }}
                              style={{ width: '100%', background: '#121212', border: '1px solid rgba(255,255,255,0.15)', color: '#fff', fontSize: 10, borderRadius: 4, padding: 3 }}
                            >
                              <option value="">Select</option>
                              {Array.from(new Set(editableFields.map((f) => f.module_name))).map((m) => (
                                <option key={m} value={m}>{m}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label style={{ fontSize: 9, color: '#94a3b8' }}>To Field</label>
                            <select
                              value={newRelToField}
                              onChange={(e) => setNewRelToField(e.target.value)}
                              style={{ width: '100%', background: '#121212', border: '1px solid rgba(255,255,255,0.15)', color: '#fff', fontSize: 10, borderRadius: 4, padding: 3 }}
                            >
                              <option value="">Select</option>
                              {editableFields.filter((f) => f.module_name === newRelToMod).map((f) => (
                                <option key={f.source_name} value={f.source_name}>{f.source_name}</option>
                              ))}
                            </select>
                          </div>
                        </div>

                        <div style={{ display: 'flex', gap: 6 }}>
                          <select
                            value={newRelType}
                            onChange={(e) => setNewRelType(e.target.value)}
                            style={{ flex: 1, background: '#121212', border: '1px solid rgba(255,255,255,0.15)', color: '#c084fc', fontSize: 10, borderRadius: 4, padding: 3 }}
                          >
                            {RELATIONSHIP_TYPES.map((rt) => (
                              <option key={rt} value={rt}>{rt}</option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={handleAddRelationship}
                            style={{ padding: '4px 10px', background: '#a855f7', color: '#fff', border: 'none', borderRadius: 4, fontSize: 10, fontWeight: 700, cursor: 'pointer' }}
                          >
                            Save Link
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Relationships list */}
                    <div style={{ flex: 1, overflowY: 'auto', padding: 10, display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {editableRelationships.length === 0 ? (
                        <div style={{ color: '#64748b', fontSize: 11, textAlign: 'center', padding: '20px 0' }}>
                          No relationships defined yet. Click &quot;Add Link&quot; above to connect tables.
                        </div>
                      ) : (
                        editableRelationships.map((rel, rIdx) => (
                          <div
                            key={rIdx}
                            style={{
                              padding: '8px 10px',
                              borderRadius: 6,
                              background: '#181818',
                              border: '1px solid rgba(255, 255, 255, 0.06)',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                            }}
                          >
                            <div style={{ fontSize: 11 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 5, color: '#fff' }}>
                                <span style={{ color: '#d4af37', fontWeight: 600 }}>{rel.from_module}.{rel.from_field}</span>
                                <span style={{ color: '#c084fc', fontSize: 10 }}>──({rel.relationship_type})──&gt;</span>
                                <span style={{ color: '#38bdf8', fontWeight: 600 }}>{rel.to_module}.{rel.to_field}</span>
                              </div>
                              {rel.description && (
                                <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>{rel.description}</div>
                              )}
                            </div>
                            <button
                              type="button"
                              onClick={() => handleRemoveRelationship(rIdx)}
                              style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer', padding: 2 }}
                            >
                              <IconTrash size={12} />
                            </button>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      {/* ── HISTORY DRAWER (TRACK UPLOADED FILES & SOURCES) ─────────── */}
      {showHistoryDrawer && (
        <>
          <div
            onClick={() => setShowHistoryDrawer(false)}
            style={{
              position: 'fixed',
              inset: 0,
              background: 'rgba(0, 0, 0, 0.7)',
              backdropFilter: 'blur(4px)',
              zIndex: 90,
            }}
          />
          <div
            style={{
              position: 'fixed',
              top: 0,
              right: 0,
              bottom: 0,
              width: 440,
              maxWidth: '92vw',
              background: '#0e0e0e',
              borderLeft: '1px solid rgba(212, 175, 55, 0.3)',
              boxShadow: '-10px 0 40px rgba(0, 0, 0, 0.8)',
              zIndex: 100,
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            {/* Drawer Header */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '16px 20px',
                borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                background: '#141414',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <IconHistory size={20} color="#d4af37" />
                <div>
                  <div style={{ fontSize: 14, fontWeight: 700, color: '#fff' }}>Sources & Upload History</div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>
                    Track, load, and edit uploaded files & schemas
                  </div>
                </div>
              </div>
              <button
                onClick={() => setShowHistoryDrawer(false)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#94a3b8',
                  cursor: 'pointer',
                  padding: 4,
                }}
              >
                <IconX size={18} />
              </button>
            </div>

            {/* Search & Refresh */}
            <div style={{ padding: '12px 20px', borderBottom: '1px solid rgba(255, 255, 255, 0.05)', display: 'flex', gap: 8 }}>
              <div style={{ position: 'relative', flex: 1 }}>
                <IconSearch size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: '#64748b' }} />
                <input
                  type="text"
                  placeholder="Filter sources by name or type..."
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                  style={{
                    width: '100%',
                    background: '#171717',
                    border: '1px solid rgba(255, 255, 255, 0.12)',
                    borderRadius: 6,
                    padding: '6px 10px 6px 30px',
                    color: '#fff',
                    fontSize: 12,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </div>
              <button
                onClick={fetchSourcesHistory}
                title="Refresh History"
                style={{
                  background: 'rgba(255, 255, 255, 0.05)',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  borderRadius: 6,
                  padding: '6px 10px',
                  color: '#d4af37',
                  cursor: 'pointer',
                }}
              >
                <IconRefresh size={14} className={loadingHistory ? 'animate-spin' : ''} />
              </button>
            </div>

            {/* Source List */}
            <div style={{ flex: 1, overflowY: 'auto', padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: 12 }}>
              {loadingHistory ? (
                <div style={{ textAlign: 'center', padding: '40px 0', color: '#94a3b8', fontSize: 13 }}>
                  <IconRefresh size={20} className="animate-spin" style={{ margin: '0 auto 8px' }} />
                  Loading history...
                </div>
              ) : historySources
                  .filter((s) => {
                    if (!historySearch.trim()) return true;
                    const q = historySearch.toLowerCase();
                    return (
                      (s.name || '').toLowerCase().includes(q) ||
                      (s.source_type || '').toLowerCase().includes(q) ||
                      (s.status || '').toLowerCase().includes(q)
                    );
                  })
                  .length === 0 ? (
                <div style={{ textAlign: 'center', padding: '40px 20px', color: '#64748b', fontSize: 13 }}>
                  No sources found. Upload a file or connect a REST API to get started!
                </div>
              ) : (
                historySources
                  .filter((s) => {
                    if (!historySearch.trim()) return true;
                    const q = historySearch.toLowerCase();
                    return (
                      (s.name || '').toLowerCase().includes(q) ||
                      (s.source_type || '').toLowerCase().includes(q) ||
                      (s.status || '').toLowerCase().includes(q)
                    );
                  })
                  .map((s) => {
                    const isActive = s.id === sourceId;
                    return (
                      <div
                        key={s.id}
                        style={{
                          background: isActive ? 'rgba(212, 175, 55, 0.08)' : '#161616',
                          border: isActive ? '1px solid #d4af37' : '1px solid rgba(255, 255, 255, 0.08)',
                          borderRadius: 8,
                          padding: '12px 14px',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 8,
                          transition: 'all 0.15s ease',
                        }}
                      >
                        {/* Top row */}
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, overflow: 'hidden' }}>
                            <span style={{ fontWeight: 700, fontSize: 13, color: '#fff', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                              {s.name || `Source #${s.id}`}
                            </span>
                            {isActive && (
                              <span
                                style={{
                                  fontSize: 9,
                                  fontWeight: 700,
                                  textTransform: 'uppercase',
                                  padding: '1px 6px',
                                  borderRadius: 4,
                                  background: '#d4af37',
                                  color: '#000',
                                }}
                              >
                                Active
                              </span>
                            )}
                          </div>
                          <span
                            style={{
                              fontSize: 10,
                              textTransform: 'uppercase',
                              padding: '2px 6px',
                              borderRadius: 4,
                              background:
                                s.source_type === 'api'
                                  ? 'rgba(168, 85, 247, 0.15)'
                                  : s.source_type === 'excel'
                                  ? 'rgba(34, 197, 94, 0.15)'
                                  : 'rgba(56, 189, 248, 0.15)',
                              color:
                                s.source_type === 'api'
                                  ? '#c084fc'
                                  : s.source_type === 'excel'
                                  ? '#4ade80'
                                  : '#38bdf8',
                              fontWeight: 600,
                            }}
                          >
                            {s.source_type}
                          </span>
                        </div>

                        {/* Details & Status */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 11, color: '#94a3b8' }}>
                          <span>
                            <strong>{s.modules_count || 0}</strong> Tables
                          </span>
                          <span>•</span>
                          <span>
                            <strong>{s.records_count || 0}</strong> Records
                          </span>
                          <span>•</span>
                          <span style={{ color: '#4ade80' }}>{s.status}</span>
                        </div>

                        {/* Date */}
                        <div style={{ fontSize: 10, color: '#64748b' }}>
                          {s.updated_at ? `Updated: ${new Date(s.updated_at).toLocaleString()}` : `Created: ${new Date(s.created_at).toLocaleString()}`}
                        </div>

                        {/* Actions */}
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 8, paddingTop: 4, borderTop: '1px solid rgba(255, 255, 255, 0.05)' }}>
                          <button
                            onClick={(e) => handleDeleteSource(s.id, e)}
                            title="Delete source"
                            style={{
                              background: 'transparent',
                              border: 'none',
                              color: '#ef4444',
                              cursor: 'pointer',
                              padding: '4px 6px',
                              borderRadius: 4,
                              display: 'flex',
                              alignItems: 'center',
                              gap: 4,
                              fontSize: 11,
                            }}
                          >
                            <IconTrash size={12} />
                            <span>Delete</span>
                          </button>

                          <button
                            onClick={() => {
                              loadExistingSource(s.id);
                              setShowHistoryDrawer(false);
                            }}
                            style={{
                              background: isActive ? 'transparent' : 'linear-gradient(135deg, #d4af37 0%, #f5c249 100%)',
                              border: isActive ? '1px solid rgba(212, 175, 55, 0.5)' : 'none',
                              color: isActive ? '#d4af37' : '#000',
                              fontWeight: 700,
                              fontSize: 11,
                              padding: '5px 12px',
                              borderRadius: 5,
                              cursor: 'pointer',
                            }}
                          >
                            {isActive ? 'Reload / Open' : 'Open in Studio'}
                          </button>
                        </div>
                      </div>
                    );
                  })
              )}
            </div>

            {/* Footer: Upload New */}
            <div
              style={{
                padding: '14px 20px',
                borderTop: '1px solid rgba(255, 255, 255, 0.1)',
                background: '#141414',
              }}
            >
              <button
                onClick={() => {
                  handleReset();
                  setShowHistoryDrawer(false);
                }}
                style={{
                  width: '100%',
                  padding: '8px 14px',
                  borderRadius: 6,
                  background: 'rgba(255, 255, 255, 0.08)',
                  border: '1px solid rgba(255, 255, 255, 0.15)',
                  color: '#fff',
                  fontWeight: 600,
                  fontSize: 12,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 6,
                }}
              >
                <IconPlus size={14} />
                <span>New File Upload / API Connection</span>
              </button>
            </div>
          </div>
        </>
      )}

      {/* ── DYNAMIC ADD TABLE MODAL ──────────────────────────────────── */}
      {showAddTableModal && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.75)',
            backdropFilter: 'blur(6px)',
            zIndex: 110,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: 20,
          }}
        >
          <div
            style={{
              width: 560,
              maxWidth: '95vw',
              maxHeight: '90vh',
              background: '#121212',
              border: '1px solid rgba(212, 175, 55, 0.4)',
              borderRadius: 12,
              boxShadow: '0 20px 50px rgba(0, 0, 0, 0.9)',
              display: 'flex',
              flexDirection: 'column',
              overflow: 'hidden',
            }}
          >
            {/* Modal Header */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '14px 18px',
                borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
                background: '#171717',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <IconTable size={18} color="#d4af37" />
                <span style={{ fontSize: 14, fontWeight: 700, color: '#fff' }}>Insert New Table / Module</span>
              </div>
              <button
                onClick={() => setShowAddTableModal(false)}
                style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer' }}
              >
                <IconX size={16} />
              </button>
            </div>

            {/* Modal Body */}
            <div style={{ padding: 18, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div>
                <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#94a3b8', marginBottom: 4 }}>
                  Table / Entity Name <span style={{ color: '#ef4444' }}>*</span>
                </label>
                <input
                  type="text"
                  placeholder="e.g. Production_Staff, Tags, Inventory..."
                  value={newTableName}
                  onChange={(e) => setNewTableName(e.target.value)}
                  style={{
                    width: '100%',
                    background: '#1a1a1a',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    borderRadius: 6,
                    padding: '7px 10px',
                    color: '#fff',
                    fontSize: 12,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: 11, fontWeight: 600, color: '#94a3b8', marginBottom: 4 }}>
                  Description (Optional)
                </label>
                <input
                  type="text"
                  placeholder="Brief purpose of this table..."
                  value={newTableDesc}
                  onChange={(e) => setNewTableDesc(e.target.value)}
                  style={{
                    width: '100%',
                    background: '#1a1a1a',
                    border: '1px solid rgba(255, 255, 255, 0.15)',
                    borderRadius: 6,
                    padding: '7px 10px',
                    color: '#fff',
                    fontSize: 12,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </div>

              {/* Fields Builder */}
              <div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                  <label style={{ fontSize: 11, fontWeight: 600, color: '#94a3b8' }}>
                    Columns / Fields ({newTableFields.length})
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setNewTableFields((prev) => [
                        ...prev,
                        { name: `col_${prev.length + 1}`, data_type: 'string', is_mandatory: false },
                      ])
                    }
                    style={{
                      background: 'transparent',
                      border: 'none',
                      color: '#d4af37',
                      fontSize: 11,
                      fontWeight: 600,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 4,
                    }}
                  >
                    <IconPlus size={12} />
                    <span>Add Column</span>
                  </button>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 180, overflowY: 'auto' }}>
                  {newTableFields.map((fld, idx) => (
                    <div
                      key={idx}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 8,
                        background: '#171717',
                        padding: '6px 10px',
                        borderRadius: 6,
                        border: '1px solid rgba(255, 255, 255, 0.08)',
                      }}
                    >
                      <input
                        type="text"
                        placeholder="Column name"
                        value={fld.name}
                        onChange={(e) => {
                          const val = e.target.value;
                          setNewTableFields((prev) => {
                            const updated = [...prev];
                            updated[idx].name = val;
                            return updated;
                          });
                        }}
                        style={{
                          flex: 1,
                          background: 'transparent',
                          border: '1px solid rgba(255, 255, 255, 0.1)',
                          borderRadius: 4,
                          padding: '4px 8px',
                          color: '#fff',
                          fontSize: 11,
                          outline: 'none',
                        }}
                      />

                      <select
                        value={fld.data_type}
                        onChange={(e) => {
                          const val = e.target.value;
                          setNewTableFields((prev) => {
                            const updated = [...prev];
                            updated[idx].data_type = val;
                            return updated;
                          });
                        }}
                        style={{
                          background: '#121212',
                          border: '1px solid rgba(255, 255, 255, 0.15)',
                          borderRadius: 4,
                          padding: '4px 6px',
                          color: '#f5c249',
                          fontSize: 11,
                        }}
                      >
                        {DATA_TYPES.map((dt) => (
                          <option key={dt} value={dt}>{dt}</option>
                        ))}
                      </select>

                      <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 10, color: '#94a3b8', cursor: 'pointer' }}>
                        <input
                          type="checkbox"
                          checked={fld.is_mandatory}
                          onChange={(e) => {
                            const val = e.target.checked;
                            setNewTableFields((prev) => {
                              const updated = [...prev];
                              updated[idx].is_mandatory = val;
                              return updated;
                            });
                          }}
                        />
                        <span>Required</span>
                      </label>

                      {newTableFields.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setNewTableFields((prev) => prev.filter((_, i) => i !== idx))}
                          style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer', padding: 2 }}
                        >
                          <IconTrash size={13} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Modal Footer */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'flex-end',
                gap: 10,
                padding: '12px 18px',
                borderTop: '1px solid rgba(255, 255, 255, 0.1)',
                background: '#171717',
              }}
            >
              <button
                type="button"
                onClick={() => setShowAddTableModal(false)}
                style={{
                  padding: '6px 14px',
                  borderRadius: 6,
                  background: 'transparent',
                  border: '1px solid rgba(255, 255, 255, 0.15)',
                  color: '#94a3b8',
                  fontSize: 12,
                  cursor: 'pointer',
                }}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleCreateNewTable}
                style={{
                  padding: '7px 18px',
                  borderRadius: 6,
                  background: 'linear-gradient(135deg, #d4af37 0%, #f5c249 100%)',
                  border: 'none',
                  color: '#000',
                  fontWeight: 700,
                  fontSize: 12,
                  cursor: 'pointer',
                }}
              >
                Create Table
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
