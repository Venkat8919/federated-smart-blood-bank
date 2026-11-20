# Inter-Bank Blood Sharing & Transfer Workflow

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Clinical Role:** Decision Support System (DSS) with Enforced Human Verification  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. Clinical Principles & Operational Boundaries

The inter-bank blood sharing module addresses geographical inventory imbalances—allowing a blood bank facing a critical stockout to requisition surplus blood from a neighboring regional blood bank before units approach expiration.

### The Cardinal Rule: Non-Autonomous Clinical Decision Support
Under no circumstances does this platform execute autonomous clinical decisions, automatic blood unit dispatches, or unverified cross-matching.
- **The System's Role:** Provide algorithmic intelligence, calculate travel and cold-chain feasibility, rank compatible inventory candidates, and highlight safety risks.
- **The Human's Role:** All blood transfers require **explicit, independent digital authorizations from two licensed Medical Officers**:
  1. The **Requesting Bank Medical Officer** who initiates the request and confirms clinical necessity.
  2. The **Supplying Bank Medical Officer** who physically inspects the surplus inventory, approves the reservation, and signs off on release.
- **Transfusion Verification Disclaimer:** Compatibility calculations inside this platform are operational transfer guides. Prior to administering any blood product to a patient, the receiving hospital laboratory **must perform standard physical cross-matching tests** (major/minor cross-match and antibody screening).

---

## 2. Multi-Factor Transfer Feasibility Index (TFI)

When a blood bank experiences a verified shortage, the system evaluates all candidate blood banks advertising surplus or holding compatible excess stock. It computes a normalized **Transfer Feasibility Index (TFI)**:

$$\text{TFI} = w_1 S_{\text{comp}} + w_2 S_{\text{dist}} + w_3 S_{\text{exp}} + w_4 S_{\text{cold}} + w_5 S_{\text{prio}}$$

where weights $\sum_{i=1}^5 w_i = 1.0$ (Default weights: $w_1 = 0.30$, $w_2 = 0.20$, $w_3 = 0.25$, $w_4 = 0.15$, $w_5 = 0.10$).

```
+----------------------------------------------------------------------------------------------------+
| TFI COMPONENT SCORING FORMULATION                                                                   |
+----------------------+----------------+------------------------------------------------------------+
| Component Metric     | Mathematical   | Scoring Logic & Clinical Rules                             |
|                      | Representation |                                                            |
+----------------------+----------------+------------------------------------------------------------+
| 1. Compatibility     | S_comp in      | 1.0 = Exact ABO/Rh match (e.g., A+ to A+).                 |
|    Score             | [0.0, 1.0]     | 0.8 = Clinically compatible alternative (e.g., O- to A+).   |
|                      |                | 0.0 = Incompatible (hard disqualification filter).         |
+----------------------+----------------+------------------------------------------------------------+
| 2. Distance &        | S_dist in      | Computed from road travel time T_transit:                  |
|    Transit Time      | [0.0, 1.0]     | S_dist = max(0, 1 - (T_transit / T_max_allowable))         |
|                      |                | If T_transit > T_max_allowable (e.g. 4 hrs), S_dist = 0.   |
+----------------------+----------------+------------------------------------------------------------+
| 3. Expiry Margin     | S_exp in       | Remaining shelf life T_rem after transit and buffer:       |
|    Score             | [0.0, 1.0]     | S_exp = (T_rem - T_transit - T_safety_buffer) / T_shelf    |
|                      |                | Disqualifies units that would arrive near or past expiry.  |
+----------------------+----------------+------------------------------------------------------------+
| 4. Cold-Chain        | S_cold in      | Evaluates validated packaging container rating and thermal |
|    Rating            | [0.0, 1.0]     | stability track record for the transport route.             |
+----------------------+----------------+------------------------------------------------------------+
| 5. Urgency Priority  | S_prio in      | 1.0 = EMERGENCY_CODE_RED (Trauma / Maternal hemorrhage)    |
|    Weight            | [0.0, 1.0]     | 0.7 = URGENT (Surgery scheduled < 24 hours)                |
|                      |                | 0.4 = ROUTINE (Inventory buffer restock)                   |
+----------------------+----------------+------------------------------------------------------------+
```

---

## 3. Component-Specific Clinical Compatibility Matrix

In transfusion medicine, compatibility rules differ fundamentally between cellular components (PRBCs) and acellular components (Plasma/FFP).

### 3.1 Packed Red Blood Cells (PRBC) & Whole Blood
Red blood cells express surface ABO antigens. Transfused plasma antibodies from the donor must not hemolyze recipient cells.
- **Universal Donor:** O-Negative (contains no A, B, or Rh antigens).
- **Universal Recipient:** AB-Positive (expresses A, B, and Rh antigens).

| Recipient Blood Group | Compatible Donor Groups (Ranked by Preference) |
| :--- | :--- |
| **A+** | A+, A-, O+, O- |
| **A-** | A-, O- |
| **B+** | B+, B-, O+, O- |
| **B-** | B-, O- |
| **AB+** | **AB+**, AB-, A+, A-, B+, B-, O+, O- (Universal Recipient) |
| **AB-** | AB-, A-, B-, O- |
| **O+** | O+, O- |
| **O-** | **O- ONLY** (Universal Donor) |

### 3.2 Fresh Frozen Plasma (FFP) & Cryoprecipitate
Plasma contains antibodies against the missing ABO antigens. Therefore, **plasma compatibility is the exact inverse of red blood cell compatibility**:
- **Universal Plasma Donor:** AB (contains neither anti-A nor anti-B antibodies).
- **Universal Plasma Recipient:** O (contains both anti-A and anti-B antibodies, so can receive plasma from any group with minimal risk).

| Recipient Blood Group | Compatible FFP Donor Groups (Ranked by Preference) |
| :--- | :--- |
| **AB** | **AB ONLY** (Universal Donor for plasma) |
| **A** | A, AB |
| **B** | B, AB |
| **O** | **O, A, B, AB** (Universal Recipient for plasma) |

### 3.3 Platelet Concentrates
- ABO-identical platelets are strongly preferred to optimize post-transfusion platelet count increments.
- In emergencies, ABO-incompatible platelets can be transfused if plasma titers are low, but the platform flags this with an amber clinical warning for medical officer review.

---

## 4. End-to-End Transfer Lifecycle & State Machine

```mermaid
stateDiagram-v2
    [*] --> PROPOSED: System Identifies Deficit / Shortage
    PROPOSED --> REQUESTED: Requesting Medical Officer Approves Requisition
    
    REQUESTED --> SUPPLIER_APPROVED: Supplying Medical Officer Verifies Stock & Approves
    REQUESTED --> SUPPLIER_REJECTED: Supplying Officer Declines (Stock Committed Locally)
    SUPPLIER_REJECTED --> [*]
    
    SUPPLIER_APPROVED --> REQUESTER_CONFIRMED: Requesting Officer Accepts Transfer Terms
    REQUESTER_CONFIRMED --> PACKAGED: Staff Packs Insulated Container & Logs Initial Temp
    
    PACKAGED --> IN_TRANSIT: Courier Custody Handover & Departure Logged
    
    IN_TRANSIT --> DELIVERED_VERIFIED: Courier Arrives, Temp Within Specs (2°C-10°C), Signed
    IN_TRANSIT --> REJECTED_ON_ARRIVAL: Cold-Chain Breached or Physical Seal Broken
    
    DELIVERED_VERIFIED --> [*]: Units Ingested into Receiving Bank Available Stock
    REJECTED_ON_ARRIVAL --> [*]: Units Placed in Quarantine / Discard Logged
```

---

## 5. Detailed Step-by-Step Operational Workflow

### Phase 1: Deficit Detection & Candidate Ranking
1. **Trigger:** Local inventory monitor detects that available stock for group $G$ and component $C$ has dropped below the 24-hour critical threshold, or a medical officer manually initiates an inter-bank requisition.
2. **Search:** The system queries active `SurplusListing` records and available inventory across regional blood banks within a 150 km radius.
3. **Scoring:** The DSS engine computes the TFI score for each candidate bank, filtering out any bank where transit time exceeds permissible shelf life.
4. **Display:** The UI displays a ranked list of candidate supplier banks with clear badges indicating distance, estimated delivery duration, remaining shelf life, and composite score.

### Phase 2: Bi-Directional Authorized Handshake
1. **Step 1 (Request Submission):** The Requesting Medical Officer selects a candidate bank, specifies unit count, and enters digital credentials to transition the request from `PROPOSED` to `REQUESTED`.
2. **Step 2 (Supplier Verification & Reservation):**
   - The Supplying Bank's dashboard immediately highlights the incoming requisition.
   - The Supplying Medical Officer reviews current local demand projections (ensuring the release will not cause a local shortage).
   - If approved, the officer clicks **Approve & Reserve**. The system executes an atomic transaction reserving the specific physical units (`BloodUnit.status = RESERVED`) so they cannot be allocated locally.
   - If declined, the officer inputs a mandatory clinical rationale (`SUPPLIER_REJECTED`).
3. **Step 3 (Requester Confirmation):** The Requesting Medical Officer receives the confirmation and final delivery estimate, formally confirming acceptance (`REQUESTER_CONFIRMED`).

### Phase 3: Cold-Chain Packaging & Dispatch
1. Laboratory technicians at the supplying bank retrieve the reserved units from storage.
2. **Packaging Protocol:**
   - **PRBC:** Packed in calibrated insulated container with pre-chilled phase-change gel packs, maintaining 2°C to 10°C.
   - **Platelets:** Packed in specialized thermal shipper maintaining 20°C to 24°C; no direct contact with ice.
   - **FFP:** Packed with dry ice blocks maintaining $\le -18$°C.
3. **Dispatch Logging:** Technician records shipping container serial number, courier agency, driver contact, and dispatch temperature ($T_{\text{dispatch}}$).
4. Status transitions to `IN_TRANSIT`.

### Phase 4: Arrival Inspection & Verification
1. Upon vehicle arrival, the receiving bank's laboratory staff conducts an immediate physical and thermal inspection before accepting custody:
   - **Container Seal Check:** Verify tamper-evident seal is intact.
   - **Arrival Temperature ($T_{\text{arrival}}$):** Measured with calibrated probe and recorded in system.
   - **Barcodes Scanned:** Every received unit's DIN/barcode is scanned to verify exact unit identity.
2. **Admittance Decision:**
   - **Compliant ($2^\circ\text{C} \le T \le 10^\circ\text{C}$ for PRBC):** Receiving Medical Officer signs verification. Unit ownership transfers in PostgreSQL (`blood_bank_id = receiving_bank_id`), status updates to `AVAILABLE`.
   - **Non-Compliant / Thermal Breach ($T > 10^\circ\text{C}$):** System blocks automated inventory admittance. Units are placed in `QUARANTINE`, and an alert is raised for discard evaluation.

---

## 6. Cold-Chain Specifications & Safety Boundaries

```
+---------------------------------------------------------------------------------------------------+
| COLD-CHAIN LOGISTICS SPECIFICATIONS                                                               |
+----------------------+--------------------+--------------------+----------------------------------+
| Blood Component      | Standard Storage   | Permissible Transit| Maximum Safe Transit             |
|                      | Temperature        | Temperature Range  | Duration                         |
+----------------------+--------------------+--------------------+----------------------------------+
| Packed Red Blood     | +2°C to +6°C       | +2°C to +10°C      | 24 Hours in validated container  |
| Cells (PRBC)         |                    |                    | (Ideal: < 4 hours)               |
+----------------------+--------------------+--------------------+----------------------------------+
| Platelet             | +20°C to +24°C     | +20°C to +24°C     | 24 Hours (gentle agitation       |
| Concentrate          | (continuous agit.) |                    | resumed immediately on arrival)  |
+----------------------+--------------------+--------------------+----------------------------------+
| Fresh Frozen         | <= -18°C           | <= -18°C           | Until dry ice sublimation limit  |
| Plasma (FFP)         | (Frozen solid)     | (Pack in dry ice)  | (Must arrive frozen solid)       |
+----------------------+--------------------+--------------------+----------------------------------+
| Whole Blood          | +2°C to +6°C       | +2°C to +10°C      | 24 Hours in validated container  |
+----------------------+--------------------+--------------------+----------------------------------+
```

---

## 7. Chain of Custody & Tamper-Evident Audit Trails

To comply with transfusion safety guidelines and medical accountability standards, every transfer generates an immutable, non-deletable audit trail:

1. **Requisition Initiated:** Timestamp, Requesting Officer ID, Patient Token, Clinical Urgency.
2. **Supplier Approval:** Timestamp, Supplying Officer ID, Units Reserved, Forecast Buffer Check.
3. **Packaging Signed Off:** Timestamp, Technician ID, Container Barcode, Initial Temperature.
4. **Courier Handover:** Timestamp, Courier Name, Tracking Number, Waybill ID.
5. **Receipt Signed Off:** Timestamp, Receiving Officer ID, Arrival Temperature, Physical Inspection Outcome, Admitted Unit Count.
6. **Breach / Discard (if applicable):** Incident report, temperature log attachment, regulatory discard certificate.
