SET NAMES utf8mb4;
-- 医生申请。已有数据库可单独执行此段，保留原有账号和排班。
CREATE TABLE IF NOT EXISTS doctor_applications (
    user_id BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NOT NULL,
    license_no VARCHAR(64) NOT NULL,
    title VARCHAR(64) NOT NULL,
    status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
    applied_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME(6) NULL,
    reason VARCHAR(200) NULL,
    active_license VARCHAR(64) GENERATED ALWAYS AS
        (CASE WHEN status <> 'REJECTED' THEN license_no END) STORED,
    PRIMARY KEY (user_id),
    UNIQUE KEY uk_application_license (active_license),
    KEY idx_application_status (status, applied_at),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (department_id) REFERENCES departments(id),
    FOREIGN KEY (reviewed_by) REFERENCES users(id),
    CONSTRAINT chk_review CHECK (
        (status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL AND reason IS NULL)
        OR (status='APPROVED' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reason IS NULL)
        OR (status='REJECTED' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reason IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
