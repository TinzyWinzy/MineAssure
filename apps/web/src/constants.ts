export const sections = [
  'Overview',
  'Contractors',
  'Contracts',
  'Evidence',
  'Files',
  'Invoices',
  'Exceptions',
  'Disputes',
  'Approvals',
  'Reversals',
  'Exports',
  'Audit',
  'Settings',
]

export const glyphs = ['O', 'S', 'C', 'E', 'F', 'I', 'X', 'D', 'A', 'R', 'X', 'A', 'S']

export const personas = [
  'ap',
  'finance',
  'verifier',
  'verifier2',
  'preparer',
  'approver',
  'auditor',
  'admin',
  'partner',
]

export const descriptions: Record<string, string> = {
  Overview: 'Follow the evidence. Resolve the exceptions. Approve with confidence.',
  Contractors: 'Supplier identities behind every contract and invoice.',
  Contracts: 'Approved terms are the foundation of every calculation.',
  Evidence: 'Independent work records, verified by operations.',
  Files: 'Process input files, validate associations, and download ingestion outputs.',
  Invoices: 'From submitted costs to explainable, reviewed actuals.',
  Exceptions: 'A focused queue for findings that need human judgment.',
  Disputes: 'Contractor disagreements with a recorded state and resolution.',
  Approvals: 'Authorize eligible amounts with a distinct finance reviewer.',
  Reversals: 'Append-only corrections. The original decision is never edited.',
  Exports: 'Immutable approved-cost snapshots for your finance workflow.',
  Audit: 'The actor, action, and source behind every decision.',
  Settings: 'Your identity, site access, and pilot boundaries.',
}
