USE master;
GO

-- ============================================================
-- 1. Create a dedicated schema for our clean AI views
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'FDE_VIEWS')
BEGIN
    EXEC('CREATE SCHEMA FDE_VIEWS');
END
GO -- GO only works inside Microsoft terminal tools.

-- 2. Create or update the Semantic View (Translating legacy junk to clean English)
CREATE OR ALTER VIEW FDE_VIEWS.VW_ACTIVE_FLEET AS
SELECT
    TS_UTC AS [Timestamp],
    V_LAT AS [Latitude],
    V_LON AS [Longitude],
    CAST(IOT_TEMP_VAL_C AS FLOAT) AS [Current_Temperature_C],
    CGO_COND_CD AS [Cargo_Condition_Code],
    RISK_CLS_TXT AS [Risk_Classification],
    DELAY_PROB_DEC AS [Delay_Probability],
    PRT_CNG_LVL AS [Port_Congestion_Level],
    RT_RSK_IDX AS [Route_Risk_Index]
FROM dbo.TBL_SC_FLEET_HIST_RAW;
GO

-- 3. Create strict Read-Only Login & User for the AI Agent
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'usr_fde_ro')
BEGIN
    CREATE LOGIN usr_fde_ro WITH PASSWORD = 'AgentReadOnlyPass123!';
END

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'usr_fde_ro')
BEGIN
    CREATE USER usr_fde_ro FOR LOGIN usr_fde_ro;
END
GO

-- 4. Grant SELECT strictly on the clean view & DENY raw table access
GRANT SELECT ON FDE_VIEWS.VW_ACTIVE_FLEET TO usr_fde_ro;
DENY SELECT, INSERT, UPDATE, DELETE ON dbo.TBL_SC_FLEET_HIST_RAW TO usr_fde_ro;
GO
