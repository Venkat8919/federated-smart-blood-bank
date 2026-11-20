/**
 * Domain constants for Federated Smart Blood Bank.
 */

export const BloodGroups = {
  A_POSITIVE: { value: 'A_POSITIVE', label: 'A+', short: 'A+' },
  A_NEGATIVE: { value: 'A_NEGATIVE', label: 'A-', short: 'A-' },
  B_POSITIVE: { value: 'B_POSITIVE', label: 'B+', short: 'B+' },
  B_NEGATIVE: { value: 'B_NEGATIVE', label: 'B-', short: 'B-' },
  AB_POSITIVE: { value: 'AB_POSITIVE', label: 'AB+', short: 'AB+' },
  AB_NEGATIVE: { value: 'AB_NEGATIVE', label: 'AB-', short: 'AB-' },
  O_POSITIVE: { value: 'O_POSITIVE', label: 'O+', short: 'O+' },
  O_NEGATIVE: { value: 'O_NEGATIVE', label: 'O-', short: 'O-' },
};

export const BloodGroupList = Object.values(BloodGroups);

export const ComponentTypes = {
  PACKED_RED_BLOOD_CELLS: {
    code: 'PACKED_RED_BLOOD_CELLS',
    name: 'Packed Red Blood Cells (PRBC)',
    short: 'PRBC',
    shelfLifeDays: 42,
    tempRange: '2°C to 6°C',
  },
  FRESH_FROZEN_PLASMA: {
    code: 'FRESH_FROZEN_PLASMA',
    name: 'Fresh Frozen Plasma (FFP)',
    short: 'FFP',
    shelfLifeDays: 365,
    tempRange: '≤ -18°C',
  },
  PLATELET_CONCENTRATE: {
    code: 'PLATELET_CONCENTRATE',
    name: 'Platelet Concentrate',
    short: 'Platelets',
    shelfLifeDays: 5,
    tempRange: '20°C to 24°C',
  },
  WHOLE_BLOOD: {
    code: 'WHOLE_BLOOD',
    name: 'Whole Blood',
    short: 'WB',
    shelfLifeDays: 35,
    tempRange: '2°C to 6°C',
  },
  CRYOPRECIPITATE: {
    code: 'CRYOPRECIPITATE',
    name: 'Cryoprecipitate',
    short: 'Cryo',
    shelfLifeDays: 365,
    tempRange: '≤ -18°C',
  },
};

export const UserRoles = {
  SYSTEM_ADMIN: { code: 'SYSTEM_ADMIN', label: 'System Administrator', color: 'purple' },
  BANK_ADMIN: { code: 'BANK_ADMIN', label: 'Blood Bank Administrator', color: 'rose' },
  BANK_STAFF: { code: 'BANK_STAFF', label: 'Blood Bank Staff / Tech', color: 'blue' },
  HOSPITAL_STAFF: { code: 'HOSPITAL_STAFF', label: 'Hospital Requisition Staff', color: 'emerald' },
  DONOR: { code: 'DONOR', label: 'Registered Donor', color: 'slate' },
};

export const UnitStatuses = {
  COLLECTED: { label: 'Collected (Raw)', color: 'slate' },
  QUARANTINE: { label: 'Quarantine (Pending TTI)', color: 'amber' },
  TESTED_SAFE: { label: 'Tested Safe', color: 'cyan' },
  AVAILABLE: { label: 'Available in Stock', color: 'emerald' },
  RESERVED: { label: 'Reserved', color: 'indigo' },
  IN_TRANSIT: { label: 'In Transit', color: 'blue' },
  TRANSFERRED: { label: 'Transferred', color: 'purple' },
  ISSUED_PATIENT: { label: 'Issued for Transfusion', color: 'teal' },
  EXPIRED: { label: 'Expired', color: 'rose' },
  DISCARDED_BIOHAZARD: { label: 'Discarded (Biohazard)', color: 'red' },
};

export const TransferStatuses = {
  PROPOSED: { label: 'System Proposed (DSS)', color: 'slate' },
  REQUESTED: { label: 'Requested by MO', color: 'blue' },
  SUPPLIER_APPROVED: { label: 'Supplier Approved & Reserved', color: 'indigo' },
  SUPPLIER_REJECTED: { label: 'Supplier Declined', color: 'red' },
  REQUESTER_CONFIRMED: { label: 'Requester Confirmed', color: 'purple' },
  PACKAGED: { label: 'Packaged in Shipper', color: 'cyan' },
  IN_TRANSIT: { label: 'In Transit', color: 'amber' },
  DELIVERED_VERIFIED: { label: 'Delivered & Ingested', color: 'emerald' },
  REJECTED_ON_ARRIVAL: { label: 'Rejected on Arrival', color: 'rose' },
  CANCELLED: { label: 'Cancelled', color: 'gray' },
};

export const UrgencyLevels = {
  EMERGENCY_CODE_RED: { label: 'Emergency Code Red', color: 'red', priority: 1 },
  URGENT: { label: 'Urgent Clinical Need', color: 'amber', priority: 2 },
  ROUTINE: { label: 'Routine Restock', color: 'blue', priority: 3 },
};

export const AlertSeverities = {
  CRITICAL: { label: 'Critical Emergency', color: 'red' },
  WARNING: { label: 'Warning Alert', color: 'amber' },
  INFO: { label: 'Informational', color: 'blue' },
};

// Common Uppercase Enumeration Constants
export const USER_ROLES = {
  SYSTEM_ADMIN: 'SYSTEM_ADMIN',
  BANK_ADMIN: 'BANK_ADMIN',
  BANK_STAFF: 'BANK_STAFF',
  HOSPITAL_STAFF: 'HOSPITAL_STAFF',
  DONOR: 'DONOR',
};

export const BLOOD_GROUPS = {
  A_POSITIVE: { value: 'A_POSITIVE', label: 'A+', display: 'A+' },
  A_NEGATIVE: { value: 'A_NEGATIVE', label: 'A-', display: 'A-' },
  B_POSITIVE: { value: 'B_POSITIVE', label: 'B+', display: 'B+' },
  B_NEGATIVE: { value: 'B_NEGATIVE', label: 'B-', display: 'B-' },
  AB_POSITIVE: { value: 'AB_POSITIVE', label: 'AB+', display: 'AB+' },
  AB_NEGATIVE: { value: 'AB_NEGATIVE', label: 'AB-', display: 'AB-' },
  O_POSITIVE: { value: 'O_POSITIVE', label: 'O+', display: 'O+' },
  O_NEGATIVE: { value: 'O_NEGATIVE', label: 'O-', display: 'O-' },
};

export const BLOOD_COMPONENTS = ComponentTypes;
export const BLOOD_UNIT_STATUSES = UnitStatuses;
export const REQUISITION_URGENCY = UrgencyLevels;
