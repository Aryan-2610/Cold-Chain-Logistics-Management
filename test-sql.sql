select count(*) as total_rows from dbo.TBL_SC_FLEET_HIST_RAW;
SELECT TOP 10 *
FROM dbo.TBL_SC_FLEET_HIST_RAW;


-- from dbo.TBL_SC_FLEET_HIST_RAW — The actual table name:

-- dbo — Stands for Database Owner, the default schema (folder) in MS SQL Server where tables live.

-- TBL_SC_FLEET_HIST_RAW — Deliberately cryptic legacy enterprise shorthand:

-- TBL = Table

-- SC = Supply Chain

-- FLEET = Fleet / trucks

-- HIST = Historical data

-- RAW = Uncleaned / raw ingested data