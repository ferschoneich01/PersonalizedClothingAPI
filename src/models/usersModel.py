import json
from sqlalchemy.sql import text
from werkzeug.security import generate_password_hash, check_password_hash
from database import db
from .entities.users import users


class usersModel():

    @classmethod
    def get_users(cls):
        try:
            users_list = []
            rows = db.execute(text("SELECT * FROM sp_get_users()")).fetchall()

            for row in rows:
                user = users(
                    id_user=row[0], username=row[1], password=row[2],
                    email=row[3], person=row[4], role=row[5], status_user=row[6]
                )
                users_list.append(user.to_json())

            return users_list
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def get_userbyId(cls, username):
        try:
            users_list = []
            rows = db.execute(
                text("SELECT * FROM sp_get_user_by_username(:username)"),
                {"username": username}
            ).fetchall()

            for row in rows:
                user = users(
                    id_user=row[0], username=row[1], password=row[2],
                    email=row[3], person=row[4], role=row[5], status_user=row[6]
                )
                users_list.append(user.to_json())

            return users_list
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def add_user(cls, user, person):
        try:
            db.execute(
                text("CALL sp_add_user(:username, :password, :email, :cedula, :name, :lastname, :birthday, :phone, :city, :sex)"),
                {
                    "username":  user.username,
                    "password":  user.password,
                    "email":     user.email,
                    "cedula":    person.cedula,
                    "name":      person.name,
                    "lastname":  person.lastname,
                    "birthday":  person.birthday,
                    "phone":     person.phone,
                    "city":      person.city,
                    "sex":       person.sex,
                }
            )
            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def update_user(cls, user):
        try:
            db.execute(
                text("CALL sp_update_user(:id_user, :password, :role, :email, :status_user)"),
                {
                    "id_user":     user.id_user,
                    "password":    user.password,
                    "role":        user.role,
                    "email":       user.email,
                    "status_user": user.status_user,
                }
            )
            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def delete_user(cls, user):
        try:
            db.execute(
                text("CALL sp_delete_user(:id_user)"),
                {"id_user": user.id_user}
            )
            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def reset_password(cls, email, new_password):
        try:
            db.execute(
                text("CALL sp_reset_password(:email, :password)"),
                {"email": email, "password": new_password}
            )
            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def get_user_addresses(cls, username):
        try:
            user_row = db.execute(
                text("""
                    SELECT u.person, u.email, p.name, p.lastname, p.phone, p.cedula, p.city
                    FROM users u
                    LEFT JOIN person p ON p.id_person = u.person
                    WHERE u.username = :username
                    LIMIT 1
                """),
                {"username": username}
            ).fetchone()

            if not user_row or not user_row[0]:
                return {"profile": None, "addresses": []}

            person_id = user_row[0]
            profile = {
                "email":    user_row[1] or "",
                "name":     user_row[2] or "",
                "lastname": user_row[3] or "",
                "phone":    user_row[4] or "",
                "cedula":   user_row[5] or "",
                "city":     user_row[6] or "Managua",
            }

            rows = db.execute(
                text("""
                    SELECT id_address_person, address, city
                    FROM addres_persons
                    WHERE person = :person_id
                      AND COALESCE(TRIM(address), '') <> ''
                      AND COALESCE(is_active, TRUE) = TRUE
                    ORDER BY id_address_person DESC
                """),
                {"person_id": person_id}
            ).fetchall()

            seen = set()
            addresses = []
            for r in rows:
                raw_addr = (r[1] or "").strip()
                norm_key = " ".join(raw_addr.lower().split())
                if norm_key in seen:
                    continue
                seen.add(norm_key)
                addresses.append({
                    "id_address_person": r[0],
                    "address": raw_addr,
                    "city": (r[2] or "Managua").strip(),
                })

            return {"profile": profile, "addresses": addresses}
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def add_user_address(cls, username, address, city="Managua"):
        try:
            person_id = db.execute(
                text("SELECT person FROM users WHERE username = :username LIMIT 1"),
                {"username": username}
            ).scalar()

            if not person_id:
                raise ValueError("Usuario no encontrado.")

            clean_address = str(address or "").strip()
            clean_city = str(city or "Managua").strip() or "Managua"
            if not clean_address:
                raise ValueError("La dirección es requerida.")

            # Evitar duplicados exactos para la misma persona; si estaba desactivada, reactivarla
            existing = db.execute(
                text("""
                    SELECT id_address_person, address, city, COALESCE(is_active, TRUE)
                    FROM addres_persons
                    WHERE person = :person_id AND LOWER(TRIM(address)) = LOWER(:addr)
                    LIMIT 1
                """),
                {"person_id": person_id, "addr": clean_address}
            ).fetchone()

            if existing:
                if not existing[3]:
                    db.execute(
                        text("""
                            UPDATE addres_persons
                            SET is_active = TRUE,
                                city = :city
                            WHERE id_address_person = :aid
                        """),
                        {"aid": existing[0], "city": clean_city}
                    )
                    db.commit()
                return {
                    "id_address_person": existing[0],
                    "address": existing[1],
                    "city": existing[2] or clean_city,
                }

            row = db.execute(
                text("""
                    INSERT INTO addres_persons (address, person, city)
                    VALUES (:address, :person_id, :city)
                    RETURNING id_address_person, address, city
                """),
                {"address": clean_address, "person_id": person_id, "city": clean_city}
            ).fetchone()
            db.commit()

            return {
                "id_address_person": row[0],
                "address": row[1],
                "city": row[2] or clean_city,
            }
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def delete_user_address(cls, username, id_address_person):
        try:
            person_id = db.execute(
                text("SELECT person FROM users WHERE username = :username LIMIT 1"),
                {"username": username}
            ).scalar()

            if not person_id:
                return {"deleted": False, "deactivated": False, "archived": False}

            # Nunca eliminar físicamente de addres_persons para conservar trazabilidad de pedidos
            row = db.execute(
                text("""
                    UPDATE addres_persons
                    SET is_active = FALSE
                    WHERE id_address_person = :aid AND person = :person_id
                    RETURNING id_address_person
                """),
                {"aid": int(id_address_person), "person_id": person_id}
            ).fetchone()
            db.commit()
            return {"deleted": False, "deactivated": bool(row), "archived": bool(row)}
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def get_user_profile(cls, username):
        try:
            row = db.execute(
                text("""
                    SELECT
                        u.id_user,
                        u.username,
                        u.email,
                        u.role,
                        u.status_user,
                        u.person,
                        p.name,
                        p.lastname,
                        p.phone,
                        p.city,
                        p.cedula,
                        p.country,
                        up.preferences,
                        up.updated_at
                    FROM users u
                    LEFT JOIN person p ON p.id_person = u.person
                    LEFT JOIN user_preferences up ON up.username = u.username
                    WHERE u.username = :username
                    LIMIT 1
                """),
                {"username": username}
            ).fetchone()

            if not row:
                return None

            prefs = row[12] if isinstance(row[12], dict) else {}
            return {
                "id_user": row[0],
                "username": row[1],
                "email": row[2] or "",
                "role": row[3],
                "status_user": row[4],
                "id_person": row[5],
                "name": row[6] or "",
                "lastname": row[7] or "",
                "phone": row[8] or "",
                "city": row[9] or "Managua",
                "cedula": row[10] or "",
                "country": row[11] or "Nicaragua",
                "preferences": prefs,
                "updated_at": row[13].isoformat() if row[13] else None,
            }
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def update_user_profile(cls, username, data):
        try:
            user_row = db.execute(
                text("""
                    SELECT id_user, password, email, person
                    FROM users
                    WHERE username = :username
                    LIMIT 1
                """),
                {"username": username}
            ).fetchone()

            if not user_row:
                raise LookupError("Usuario no encontrado.")

            id_user, current_hash, current_email, person_id = user_row
            password_changed = False

            new_password = (data.get("new_password") or "").strip()
            if new_password:
                if len(new_password) < 6:
                    raise ValueError("La nueva contraseña debe tener al menos 6 caracteres.")
                current_password = data.get("current_password") or ""
                if not current_password:
                    raise ValueError("Debes ingresar tu contraseña actual para cambiar la clave.")

                is_hashed = isinstance(current_hash, str) and (
                    current_hash.startswith("scrypt:") or current_hash.startswith("pbkdf2:")
                )
                valid_current = (
                    check_password_hash(current_hash, current_password)
                    if is_hashed
                    else (current_hash == current_password)
                )
                if not valid_current:
                    raise ValueError("La contraseña actual es incorrecta.")

                next_hash = generate_password_hash(new_password)
                db.execute(
                    text("UPDATE users SET password = :pw WHERE id_user = :id_user"),
                    {"pw": next_hash, "id_user": id_user}
                )
                password_changed = True

            email = (data.get("email") if data.get("email") is not None else current_email or "").strip()
            if not email or "@" not in email:
                raise ValueError("Ingresa un correo electrónico válido.")

            db.execute(
                text("UPDATE users SET email = :email WHERE id_user = :id_user"),
                {"email": email, "id_user": id_user}
            )

            if person_id:
                updates = []
                params = {"pid": person_id}

                if data.get("name") is not None:
                    clean_name = str(data.get("name") or "").strip()
                    if clean_name:
                        updates.append("name = :name")
                        params["name"] = clean_name
                if "lastname" in data and data.get("lastname") is not None:
                    updates.append("lastname = :lastname")
                    params["lastname"] = str(data.get("lastname") or "").strip()
                if "phone" in data and data.get("phone") is not None:
                    updates.append("phone = :phone")
                    params["phone"] = str(data.get("phone") or "").strip()
                if data.get("city") is not None:
                    clean_city = str(data.get("city") or "Managua").strip() or "Managua"
                    updates.append("city = :city")
                    params["city"] = clean_city

                if updates:
                    db.execute(
                        text(f"UPDATE person SET {', '.join(updates)} WHERE id_person = :pid"),
                        params
                    )

            if isinstance(data.get("preferences"), dict):
                prefs_json = json.dumps(data["preferences"])
                db.execute(
                    text("""
                        INSERT INTO user_preferences (username, preferences, updated_at)
                        VALUES (:username, CAST(:prefs AS jsonb), NOW())
                        ON CONFLICT (username) DO UPDATE
                        SET preferences = CAST(:prefs AS jsonb),
                            updated_at = NOW()
                    """),
                    {"username": username, "prefs": prefs_json}
                )

            db.commit()
            profile = cls.get_user_profile(username)
            return {
                "profile": profile,
                "password_changed": password_changed,
            }
        except Exception as ex:
            db.rollback()
            raise ex