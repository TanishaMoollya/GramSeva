-- ====================================================================
-- GramSeva — Citizen Gmail OTP Authentication & Complaint Ownership
-- Migration 07: citizens table, citizen_otp_challenges table, and
-- nullable complaints.citizen_id foreign key + index.
-- ====================================================================

-- 1. Table: citizens
CREATE TABLE IF NOT EXISTS citizens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Table: citizen_otp_challenges
CREATE TABLE IF NOT EXISTS citizen_otp_challenges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    citizen_id UUID REFERENCES citizens(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'login' CHECK (mode IN ('register', 'login')),
    pending_full_name TEXT,
    pending_phone TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    consumed_at TIMESTAMPTZ,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Add nullable citizen_id FK to complaints (preserves existing & WhatsApp records)
ALTER TABLE complaints
    ADD COLUMN IF NOT EXISTS citizen_id UUID REFERENCES citizens(id) ON DELETE SET NULL;

-- 4. Performance & Lookup Indexes
CREATE INDEX IF NOT EXISTS idx_citizens_email ON citizens(email);
CREATE INDEX IF NOT EXISTS idx_citizens_phone ON citizens(phone);
CREATE INDEX IF NOT EXISTS idx_citizen_otp_email ON citizen_otp_challenges(email);
CREATE INDEX IF NOT EXISTS idx_citizen_otp_citizen_id ON citizen_otp_challenges(citizen_id);
CREATE INDEX IF NOT EXISTS idx_citizen_otp_created ON citizen_otp_challenges(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_citizen_id ON complaints(citizen_id);

-- 5. Enable Row Level Security (RLS) on citizen authentication tables
ALTER TABLE citizens ENABLE ROW LEVEL SECURITY;
ALTER TABLE citizen_otp_challenges ENABLE ROW LEVEL SECURITY;

-- Deny direct public anon access (backend service role manages OTP verification & profiles)
DROP POLICY IF EXISTS "Deny anon access to citizens" ON citizens;
CREATE POLICY "Deny anon access to citizens" ON citizens
    FOR ALL TO anon USING (false);

DROP POLICY IF EXISTS "Deny anon access to citizen_otp_challenges" ON citizen_otp_challenges;
CREATE POLICY "Deny anon access to citizen_otp_challenges" ON citizen_otp_challenges
    FOR ALL TO anon USING (false);
