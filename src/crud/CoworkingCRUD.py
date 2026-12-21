from db.DbConnector import DbConnector


class CoworkingCRUD:
    def __init__(self, db: DbConnector = None):
        self.db = db or DbConnector()

    def _query_all(self, sql: str, params: tuple = ()):
        conn = self.db.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def _execute_sql(self, sql: str, params: tuple = ()):
        conn = self.db.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def get_billings(self):
        return self._query_all("SELECT * FROM billing ORDER BY id DESC;")

    def get_meeting_bookings(self):
        return self._query_all("SELECT * FROM meeting_bookings ORDER BY start_time DESC;")

    def cancel_expired_bookings(self):
        return self._execute_sql(
            """
            UPDATE meeting_bookings
            SET status = 'cancelled'
            WHERE status = 'booked'
              AND checked_in_at IS NULL
              AND datetime(start_time, '+15 minutes') < datetime('now');
            """
        )

    def register_guest_access(self, fio: str, zone: str, purpose: str, has_2fa: bool):
        if not fio:
            return False, "ОШИБКА: Укажите ФИО посетителя."

        is_restricted = "колокац" in zone.lower() or "серверн" in zone.lower()
        if is_restricted and (not has_2fa or not purpose):
            return False, "ОШИБКА БИЗНЕС-ПРАВИЛА: Доступ в серверную (колокацию) разрешён только с 2FA и указанием цели визита!"

        guest_id = self._execute_sql("INSERT INTO guests (fio) VALUES (?);", (fio,))
        self._execute_sql(
            """
            INSERT INTO access_logs (guest_id, building_id, zone, direction, method, purpose, happened_at)
            VALUES (?, 1, ?, 'in', 'qr', ?, datetime('now'));
            """,
            (guest_id, zone, purpose),
        )

        if is_restricted:
            return True, f"Гость {fio} допущен в зону «{zone}» (2FA подтверждено)."
        return True, f"Временный пропуск для {fio} оформлен."

    def get_recent_access_logs(self, limit: int = 15):
        return self._query_all(
            "SELECT * FROM access_logs ORDER BY happened_at DESC LIMIT ?;",
            (limit,),
        )

    def get_workspaces(self):
        return self._query_all(
            """
            SELECT w.id, w.code, w.workspace_type, w.is_active, s.name AS space_name, s.floor
            FROM workspaces w
            LEFT JOIN spaces s ON w.space_id = s.id
            ORDER BY w.id;
            """
        )

    def get_meeting_rooms(self):
        return self._query_all("SELECT * FROM meeting_rooms ORDER BY id;")

    def get_report(self, q_num: str):
        if q_num == "1":
            return (
                "1. Community Managers с сертификатом медиации Workspace Network Alliance",
                self._query_all("""
                    SELECT e.id, e.fio, e.email, ec.cert_type, ec.issued_at
                    FROM employees e
                    JOIN roles r ON e.role_id = r.id
                    JOIN employee_certs ec ON ec.employee_id = e.id
                    WHERE r.code = 'manager' AND ec.cert_type LIKE '%Workspace Network Alliance%';
                """)
            )
        if q_num == "2":
            return (
                "2. Инженеры-электрики V группы (обслуживание центральных ИБП/UPS)",
                self._query_all("""
                    SELECT e.id, e.fio, e.phone, ec.cert_type, ec.expires_at
                    FROM employees e
                    JOIN employee_certs ec ON ec.employee_id = e.id
                    WHERE ec.cert_type LIKE '%V группа%' OR ec.cert_type LIKE '%UPS%';
                """)
            )
        if q_num == "3":
            return (
                "3. Загрузка зон Hot Desk по часам в здании «Монте-Веро» за прошлый месяц",
                self._query_all("""
                    SELECT strftime('%H', al.happened_at) AS hour_slot, COUNT(*) AS entries_count
                    FROM access_logs al
                    JOIN buildings b ON al.building_id = b.id
                    WHERE b.name LIKE '%Монте-Веро%' AND al.zone LIKE '%Hot Desk%'
                    GROUP BY hour_slot ORDER BY hour_slot;
                """)
            )
        if q_num == "4":
            return (
                "4. Корпоративные клиенты с расходом на кейтеринг и печать > 50 000 руб.",
                self._query_all("""
                    SELECT c.name, SUM(b.amount_rub) AS total_extra_rub
                    FROM billing b
                    JOIN companies c ON b.company_id = c.id
                    WHERE b.service_type IN ('catering', 'printing')
                    GROUP BY c.id
                    HAVING AVG(b.amount_rub) > 50000 OR SUM(b.amount_rub) > 50000;
                """)
            )
        if q_num == "5":
            return (
                "5. Операторы видеонаблюдения с аттестацией МВД по распознаванию лиц",
                self._query_all("""
                    SELECT e.id, e.fio, ec.cert_type, ec.issued_at
                    FROM employees e
                    JOIN employee_certs ec ON ec.employee_id = e.id
                    WHERE ec.cert_type LIKE '%МВД%';
                """)
            )
        if q_num == "6":
            return (
                "6. Карта доступности переговорных комнат на 10 этаже (Cisco Webex Board)",
                self._query_all("""
                    SELECT mr.name, mr.status, mr.capacity, mr.has_webex, s.floor
                    FROM meeting_rooms mr
                    JOIN spaces s ON mr.space_id = s.id
                    WHERE s.floor = 10;
                """)
            )
        if q_num == "7":
            return (
                "7. История перемещений гостя Иванова П.С. за вчерашний день",
                self._query_all("""
                    SELECT g.fio, al.zone, al.direction, al.method, al.happened_at
                    FROM access_logs al
                    JOIN guests g ON al.guest_id = g.id
                    WHERE g.fio LIKE '%Иванов П.С.%'
                      AND date(al.happened_at) = date('now', '-1 day')
                    ORDER BY al.happened_at;
                """)
            )
        if q_num == "8":
            return (
                "8. Резиденты ООО «ТехноСтрой» с истекающим договором субаренды через 10 дней",
                self._query_all("""
                    SELECT c.name AS company, ct.contract_type, ct.end_date, s.name AS space_name
                    FROM contracts ct
                    JOIN companies c ON ct.company_id = c.id
                    LEFT JOIN spaces s ON ct.space_id = s.id
                    WHERE c.name LIKE '%ТехноСтрой%'
                      AND ct.contract_type = 'subarenda'
                      AND date(ct.end_date) <= date('now', '+10 days')
                      AND ct.status = 'active';
                """)
            )
        if q_num == "9":
            return (
                "9. Общая полезная площадь (GLA) по типам помещений и вакантность",
                self._query_all("""
                    SELECT space_type,
                           SUM(area_m2) AS total_area_m2,
                           SUM(CASE WHEN is_occupied = 0 THEN area_m2 ELSE 0 END) AS vacant_area_m2,
                           ROUND(100.0 * SUM(CASE WHEN is_occupied = 0 THEN area_m2 ELSE 0 END) / NULLIF(SUM(area_m2), 0), 2) AS vacancy_percent
                    FROM spaces
                    GROUP BY space_type;
                """)
            )
        if q_num == "10":
            return (
                "10. Потребление электроэнергии (кВт⋅ч) арендатором «Отдел разработки Альфа-Банк»",
                self._query_all("""
                    SELECT c.name, SUM(sd.value) AS total_kwh, sd.unit
                    FROM sensor_data sd
                    JOIN companies c ON sd.company_id = c.id
                    WHERE c.name LIKE '%Альфа-Банк%' AND sd.sensor_type = 'electricity'
                    GROUP BY c.id;
                """)
            )
        if q_num == "11":
            return (
                "11. Выработка ресепшн: регистрации временных посетителей в пиковые часы (09:00–10:00)",
                self._query_all("""
                    SELECT COUNT(*) AS guests_registered, b.name AS building
                    FROM access_logs al
                    JOIN buildings b ON al.building_id = b.id
                    WHERE al.guest_id IS NOT NULL
                      AND strftime('%H', al.happened_at) = '09'
                    GROUP BY b.id;
                """)
            )
        if q_num == "12":
            return (
                "12. Плотность людей (устройства Wi-Fi) в столовой филиала на проспекте Мира",
                self._query_all("""
                    SELECT b.name AS building, s.name AS zone, sd.value AS wifi_devices, sd.recorded_at
                    FROM sensor_data sd
                    JOIN buildings b ON sd.building_id = b.id
                    JOIN spaces s ON sd.space_id = s.id
                    WHERE b.address LIKE '%Мира%' AND s.space_type = 'lounge' AND sd.sensor_type = 'wifi_devices'
                    ORDER BY sd.recorded_at DESC LIMIT 5;
                """)
            )
        if q_num == "13":
            return (
                "13. Заявки Helpdesk об отсутствии интернета в кабинете №402 в статусе «Новая» > 30 мин",
                self._query_all("""
                    SELECT ht.id, ht.title, ht.description, ht.status, ht.created_at
                    FROM helpdesk_tickets ht
                    LEFT JOIN spaces s ON ht.space_id = s.id
                    WHERE (s.name LIKE '%402%' OR ht.title LIKE '%402%')
                      AND ht.status = 'new'
                      AND datetime(ht.created_at) <= datetime('now', '-30 minutes');
                """)
            )
        if q_num == "14":
            return (
                "14. Выработка клининга: площадь офисного пространства на ночную смену",
                self._query_all("""
                    SELECT b.name AS building, SUM(s.area_m2) AS total_office_m2
                    FROM spaces s
                    JOIN buildings b ON s.building_id = b.id
                    WHERE s.space_type = 'office'
                    GROUP BY b.id;
                """)
            )
        return self.get_report("1")