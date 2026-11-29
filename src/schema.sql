-- Stores equipment specifications, stock counts, and storage locations.
CREATE TABLE IF NOT EXISTS items (
  item_id INTEGER PRIMARY KEY,
  name TEXT NOT NULL 
    CHECK (length(trim(name)) > 0),
  category TEXT NOT NULL 
    CHECK (length(trim(category)) > 0),
  manufacturer TEXT NOT NULL 
    CHECK (length(trim(manufacturer)) > 0),
  model TEXT NOT NULL 
    CHECK (length(trim(model)) > 0),
  serial_no TEXT NOT NULL UNIQUE 
    CHECK (length(trim(serial_no)) > 0),
	-- Zero means out of stock. The item stays visible in the catalog.
  quantity INTEGER NOT NULL
    CHECK (typeof(quantity) = 'integer' AND quantity >= 0),
  condition TEXT NOT NULL 
    CHECK (condition IN ('Good', 'Damaged', 'Lost')),
  storage_location TEXT NOT NULL 
    CHECK (length(trim(storage_location)) > 0),
	-- The app validates the acquisition date and supplies it in YYYY-MM-DD format.
  date_acquired TEXT NOT NULL,
  -- Store timestamps in UTC and display them in Philippine time.
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  -- Set updated_at explicitly when editing an item.
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  -- Store only the saved filename. NULL means no photo is attached.
  image_filename TEXT NULL
);

-- Each loan records one borrowed unit.
CREATE TABLE IF NOT EXISTS loans (
  loan_id INTEGER PRIMARY KEY,
  item_id INTEGER NOT NULL REFERENCES items(item_id),
  -- Keep borrower IDs as text to preserve leading zeroes.
  borrower_id TEXT NOT NULL
    CHECK (length(trim(borrower_id)) > 0),
  borrower_name TEXT NOT NULL
    CHECK (length(trim(borrower_name)) > 0),
  purpose TEXT NOT NULL
    CHECK (length(trim(purpose)) > 0),
  borrower_role TEXT NOT NULL
    CHECK (borrower_role IN ('Faculty', 'Student')),
  borrowed_at TEXT NOT NULL DEFAULT (datetime('now')),
  due_date TEXT NOT NULL,
  -- A loan stays active while returned_at is NULL.
  returned_at TEXT,
  return_condition TEXT
    CHECK (return_condition IN('Good', 'Damaged', 'Lost')),
  owner_account_id INTEGER REFERENCES accounts(account_id)
);

-- Request IDs preserve arrival order, even when timestamps are equal.
CREATE TABLE IF NOT EXISTS waitlist_requests (
  request_id INTEGER PRIMARY KEY,
  item_id INTEGER NOT NULL REFERENCES items(item_id),
  borrower_id TEXT NOT NULL
    CHECK (length(trim(borrower_id)) > 0),
  borrower_name TEXT NOT NULL
    CHECK (length(trim(borrower_name)) > 0),
  borrower_role TEXT NOT NULL
    CHECK (borrower_role IN ('Faculty', 'Student')),
  requested_at TEXT NOT NULL DEFAULT (datetime('now')),
  -- A return ID marks this request Ready and reserves one unit.
  promotion_loan_id INTEGER REFERENCES loans(loan_id),
  -- Pickup converts the hold into this active loan.
  pickup_loan_id INTEGER REFERENCES loans(loan_id),
  owner_account_id INTEGER REFERENCES accounts(account_id)
);

CREATE INDEX IF NOT EXISTS waitlist_requests_by_item
  ON waitlist_requests (item_id, request_id);

-- Store local account identities and password verification data.
CREATE TABLE IF NOT EXISTS accounts (
  account_id INTEGER PRIMARY KEY,
  login_name TEXT NOT NULL UNIQUE CHECK (length(trim(login_name)) > 0),
  display_name TEXT NOT NULL CHECK (length(trim(display_name)) > 0),
  role TEXT NOT NULL CHECK (role IN ('Admin', 'Student', 'Faculty')),
  school_id TEXT COLLATE NOCASE UNIQUE,
  password_salt BLOB NOT NULL
    CHECK (typeof(password_salt) = 'blob' AND length(password_salt) = 16),
  password_hash BLOB NOT NULL
    CHECK (typeof(password_hash) = 'blob' AND length(password_hash) = 32),
  password_iterations INTEGER NOT NULL
    CHECK (typeof(password_iterations) = 'integer' AND password_iterations > 0),
  CHECK (
    (role = 'Admin' AND school_id IS NULL)
    OR (role IN ('Student', 'Faculty') AND school_id IS NOT NULL
        AND length(trim(school_id)) > 0)
  )
);

CREATE TABLE IF NOT EXISTS audit_events (
  event_id INTEGER PRIMARY KEY,
  occurred_at TEXT NOT NULL DEFAULT (datetime('now')),
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  record_id INTEGER NOT NULL
);
