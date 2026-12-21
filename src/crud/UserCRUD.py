from db.DbConnector import DbConnector


class UserCRUD:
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

    def authenticate(self, login: str, password: str):
        rows = self._query_all(
            """
            SELECT e.id, e.fio, e.login, r.code AS role_code
            FROM employees e
            LEFT JOIN roles r ON e.role_id = r.id
            WHERE e.login = ? AND e.password = ? AND e.is_active = 1;
            """,
            (login, password),
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return self._query_all(
            """
            SELECT e.id, e.fio, e.login, e.email, e.phone, e.is_active, r.title AS role_title
            FROM employees e
            LEFT JOIN roles r ON e.role_id = r.id
            ORDER BY e.id;
            """
        )

    def get_all_roles(self):
        return self._query_all("SELECT id, code, title FROM roles ORDER BY id;")