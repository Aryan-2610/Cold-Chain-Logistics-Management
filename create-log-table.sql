create table FDE_VIEWS.AgentAuditLog(
    LogID INT IDENTITY(1,1) PRIMARY KEY,
    TIMESTAMP DATETIME DEFAULT GETDATE(),
    SessionID VARCHAR(50),
    NodeExecuted VARCHAR(50),
    ToolName VARCHAR(100),
    Content NVARCHAR(MAX) --nvarchar to safely handle json string , large llm o/ps
)

GRANT INSERT ON FDE_VIEWS.AgentAuditLog to USR_FDE_RO 