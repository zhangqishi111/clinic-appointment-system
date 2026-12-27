-- 仅供已有的 phone 可空库升级一次。先选中业务库，核实并补齐下列患者的真实手机号。
-- 如仍有缺失，InnoDB 会拒绝整条 ALTER，不会为患者生成替代号码。
SELECT id, user_id FROM patients WHERE phone IS NULL OR CHAR_LENGTH(TRIM(phone)) = 0;

ALTER TABLE patients
    MODIFY COLUMN phone VARCHAR(32) NOT NULL,
    ADD CONSTRAINT chk_patients_phone CHECK (CHAR_LENGTH(TRIM(phone)) > 0);
