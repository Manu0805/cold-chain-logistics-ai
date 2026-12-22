-- Security and semantic layer. Safe to run again.
-- Run with: python scripts/setup_security.py (fills in the $(...) values from .env)

IF SCHEMA_ID('FDE_Views') IS NULL EXEC('CREATE SCHEMA FDE_Views AUTHORIZATION dbo');
GO

-- Readable names over the cryptic legacy table. The agent only ever sees this.
CREATE OR ALTER VIEW FDE_Views.VW_ACTIVE_FLEET AS
SELECT
    TS_UTC       AS recorded_at_utc,
    V_LAT        AS latitude,
    V_LON        AS longitude,
    I_TMP_VAL_C  AS cargo_temperature_c,
    ETA_VAR_HR   AS eta_delay_hours,
    TRF_CNG_LVL  AS traffic_congestion_level,
    PRT_CNG_IDX  AS port_congestion_index,
    WX_SEV_IDX   AS weather_severity,
    CRG_CND_STS  AS cargo_condition,
    RTE_RSK_LVL  AS route_risk_level,
    DSRPT_SCR    AS disruption_likelihood,
    DLY_PROB     AS delay_probability,
    RSK_CLS      AS risk_classification,
    DLV_TM_DEV   AS delivery_time_deviation_hours,
    SHP_CST_USD  AS shipping_cost_usd,
    DRV_BHV_SCR  AS driver_behavior_score,
    FTG_MON_SCR  AS driver_fatigue_score
FROM dbo.TBL_SC_FLEET_HISTO;
GO

IF OBJECT_ID('FDE_Views.AGENT_AUDIT_LOG') IS NULL
CREATE TABLE FDE_Views.AGENT_AUDIT_LOG (
    id          BIGINT IDENTITY PRIMARY KEY,
    logged_at   DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    session_id  NVARCHAR(64)  NOT NULL,
    node_name   NVARCHAR(64)  NOT NULL,
    tool_name   NVARCHAR(128) NULL,
    content     NVARCHAR(MAX) NOT NULL
);
GO

IF SUSER_ID('$(AGENT_USER)') IS NULL
    CREATE LOGIN [$(AGENT_USER)] WITH PASSWORD = '$(AGENT_PASSWORD)';
ELSE
    ALTER LOGIN [$(AGENT_USER)] WITH PASSWORD = '$(AGENT_PASSWORD)';
IF USER_ID('$(AGENT_USER)') IS NULL
    CREATE USER [$(AGENT_USER)] FOR LOGIN [$(AGENT_USER)];
GO

GRANT SELECT ON FDE_Views.VW_ACTIVE_FLEET TO [$(AGENT_USER)];
DENY INSERT, UPDATE, DELETE ON FDE_Views.VW_ACTIVE_FLEET TO [$(AGENT_USER)];
DENY SELECT, INSERT, UPDATE, DELETE, ALTER ON SCHEMA::dbo TO [$(AGENT_USER)];
-- Append-only: the agent can add audit rows but never read or change them.
GRANT INSERT ON FDE_Views.AGENT_AUDIT_LOG TO [$(AGENT_USER)];
DENY SELECT, UPDATE, DELETE, ALTER ON FDE_Views.AGENT_AUDIT_LOG TO [$(AGENT_USER)];
GO

IF SUSER_ID('$(AUDITOR_USER)') IS NULL
    CREATE LOGIN [$(AUDITOR_USER)] WITH PASSWORD = '$(AUDITOR_PASSWORD)';
ELSE
    ALTER LOGIN [$(AUDITOR_USER)] WITH PASSWORD = '$(AUDITOR_PASSWORD)';
IF USER_ID('$(AUDITOR_USER)') IS NULL
    CREATE USER [$(AUDITOR_USER)] FOR LOGIN [$(AUDITOR_USER)];
GRANT SELECT ON FDE_Views.AGENT_AUDIT_LOG TO [$(AUDITOR_USER)];
DENY INSERT, UPDATE, DELETE, ALTER ON FDE_Views.AGENT_AUDIT_LOG TO [$(AUDITOR_USER)];
GO
