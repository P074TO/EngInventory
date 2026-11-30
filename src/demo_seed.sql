-- Apply to a fresh, disposable demo database after schema.sql.
BEGIN IMMEDIATE;
INSERT INTO items (
    name, category, manufacturer, model, serial_no, quantity, condition,
    storage_location, date_acquired
) VALUES
    ('Digital Multimeter', 'Measurement', 'Demo Instruments', 'DM-100', 'DEMO-001', 1, 'Good', 'Rack A / Shelf 2', '2026-01-12'),
    ('Oscilloscope', 'Electronics', 'Demo Instruments', 'OS-40', 'DEMO-002', 2, 'Good', 'Rack A / Shelf 3', '2026-01-12'),
    ('Soldering Station', 'Electronics', 'Demo Tools', 'SS-60', 'DEMO-003', 3, 'Good', 'Bench B / Shelf 1', '2026-02-10'),
    ('Torque Wrench', 'Hand Tools', 'Demo Tools', 'TW-40', 'DEMO-004', 2, 'Damaged', 'Service Shelf / Shelf 1', '2026-02-10'),
    ('Bench Power Supply', 'Electronics', 'Demo Instruments', 'PS-30', 'DEMO-005', 3, 'Good', 'Rack A / Shelf 1', '2026-01-12'),
    ('Vernier Caliper', 'Measurement', 'Demo Instruments', 'VC-150', 'DEMO-006', 5, 'Good', 'Rack A / Shelf 2', '2026-01-12'),
    ('Dial Indicator', 'Measurement', 'Demo Instruments', 'DI-10', 'DEMO-007', 3, 'Good', 'Rack A / Shelf 2', '2026-02-10'),
    ('Micrometer', 'Measurement', 'Demo Instruments', 'MM-25', 'DEMO-008', 3, 'Good', 'Rack A / Shelf 2', '2026-02-10'),
    ('Screwdriver Set', 'Hand Tools', 'Demo Tools', 'SD-12', 'DEMO-009', 5, 'Good', 'Rack C / Shelf 2', '2026-02-10'),
    ('Combination Pliers', 'Hand Tools', 'Demo Tools', 'CP-08', 'DEMO-010', 5, 'Good', 'Rack C / Shelf 2', '2026-02-10'),
    ('Adjustable Wrench', 'Hand Tools', 'Demo Tools', 'AW-10', 'DEMO-011', 4, 'Good', 'Rack C / Shelf 2', '2026-02-10'),
    ('Hex Key Set', 'Hand Tools', 'Demo Tools', 'HK-09', 'DEMO-012', 5, 'Good', 'Rack C / Shelf 3', '2026-02-10'),
    ('Wire Stripper', 'Electronics', 'Demo Tools', 'WS-06', 'DEMO-013', 4, 'Good', 'Bench B / Shelf 1', '2026-03-02'),
    ('Function Generator', 'Electronics', 'Demo Instruments', 'FG-20', 'DEMO-014', 2, 'Good', 'Rack A / Shelf 3', '2026-03-02'),
    ('Clamp Meter', 'Measurement', 'Demo Instruments', 'CM-400', 'DEMO-015', 3, 'Good', 'Rack A / Shelf 2', '2026-03-02'),
    ('Insulation Tester', 'Measurement', 'Demo Instruments', 'IT-500', 'DEMO-016', 1, 'Good', 'Rack A / Shelf 3', '2026-03-02'),
    ('Portable Drill', 'Power Tools', 'Demo Tools', 'PD-18', 'DEMO-017', 2, 'Good', 'Rack C / Shelf 1', '2026-03-02'),
    ('Drill Bit Set', 'Power Tools', 'Demo Tools', 'DB-19', 'DEMO-018', 3, 'Good', 'Rack C / Shelf 2', '2026-03-02'),
    ('Heat Gun', 'Power Tools', 'Demo Tools', 'HG-10', 'DEMO-019', 2, 'Good', 'Bench B / Shelf 2', '2026-03-02'),
    ('Bench Vise', 'Workshop', 'Demo Tools', 'BV-100', 'DEMO-020', 2, 'Good', 'Bench B / Shelf 2', '2026-03-02'),
    ('Safety Goggles', 'Safety', 'Demo Safety', 'SG-01', 'DEMO-021', 6, 'Good', 'Rack C / Shelf 3', '2026-03-02'),
    ('Face Shield', 'Safety', 'Demo Safety', 'FS-01', 'DEMO-022', 3, 'Good', 'Rack C / Shelf 3', '2026-03-02'),
    ('ESD Wrist Strap', 'Safety', 'Demo Safety', 'ES-01', 'DEMO-023', 4, 'Good', 'Bench B / Shelf 1', '2026-03-02'),
    ('Solder Fume Extractor', 'Safety', 'Demo Safety', 'FE-04', 'DEMO-024', 2, 'Good', 'Bench B / Shelf 2', '2026-03-02'),
    ('Laser Distance Meter', 'Measurement', 'Demo Instruments', 'LD-30', 'DEMO-025', 1, 'Lost', 'Service Shelf / Shelf 1', '2026-03-02'),
    ('Handheld Tachometer', 'Measurement', 'Demo Instruments', 'HT-10', 'DEMO-026', 2, 'Good', 'Rack A / Shelf 2', '2026-03-02'),
    ('Precision Scale', 'Measurement', 'Demo Instruments', 'PS-500', 'DEMO-027', 2, 'Good', 'Rack A / Shelf 1', '2026-03-02'),
    ('Digital Thermometer', 'Measurement', 'Demo Instruments', 'DT-20', 'DEMO-028', 3, 'Good', 'Rack A / Shelf 2', '2026-03-02'),
    ('Cable Tester', 'Electronics', 'Demo Instruments', 'CT-08', 'DEMO-029', 3, 'Good', 'Bench B / Shelf 1', '2026-03-02'),
    ('Logic Probe', 'Electronics', 'Demo Instruments', 'LP-05', 'DEMO-030', 2, 'Good', 'Bench B / Shelf 1', '2026-03-02');
INSERT INTO audit_events (actor, action, record_id)
SELECT 'system', 'add', item_id
FROM items;
COMMIT;
