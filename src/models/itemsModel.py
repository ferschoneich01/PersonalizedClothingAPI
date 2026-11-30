from sqlalchemy.sql import text
from database import db
from .entities.items import items


class itemsModel():

    # Filtro SQL para omitir artículos genéricos usados internamente por el personalizador 3D
    EXCLUDE_CUSTOM_CONDITION = (
        "COALESCE(name, '') NOT ILIKE '%(personalizado)%' "
        "AND COALESCE(description, '') NOT ILIKE 'Artículo genérico para pedidos de%'"
    )

    EXCLUDE_CUSTOM_ALIAS_CONDITION = (
        "COALESCE(i.name, '') NOT ILIKE '%(personalizado)%' "
        "AND COALESCE(i.description, '') NOT ILIKE 'Artículo genérico para pedidos de%'"
    )

    @classmethod
    def _build_items_response(cls, rows):
        if not rows:
            return []
        try:
            img_rows = db.execute(text("""
                SELECT id_item, image_url, position, is_primary 
                FROM item_images 
                ORDER BY id_item, position ASC
            """)).fetchall()
            images_by_item = {}
            for ir in img_rows:
                item_id = ir[0]
                url = ir[1]
                if item_id not in images_by_item:
                    images_by_item[item_id] = []
                images_by_item[item_id].append(url)
        except Exception:
            images_by_item = {}

        try:
            clas_rows = db.execute(text("""
                SELECT id_item, id_clasification
                FROM item_clasifications
                ORDER BY id_item, id_clasification ASC
            """)).fetchall()
            clas_by_item = {}
            for cr in clas_rows:
                cid = cr[0]
                if cid not in clas_by_item:
                    clas_by_item[cid] = []
                clas_by_item[cid].append(int(cr[1]))
        except Exception:
            clas_by_item = {}

        items_list = []
        for row in rows:
            item = items(
                id_item=row[0], name=row[1], description=row[2],
                image=row[3], price=row[4], clasification=row[5],
                category=row[6], status_item=row[7]
            )
            item_dict = item.to_json()
            item_imgs = images_by_item.get(item.id_item, [])
            if not item_imgs and item.image:
                item_imgs = [item.image]
            item_dict["images"] = item_imgs
            if item_imgs:
                item_dict["image"] = item_imgs[0]

            extra_clas = clas_by_item.get(item.id_item, [])
            merged_clas = []
            if item.clasification is not None:
                merged_clas.append(int(item.clasification))
            for c_id in extra_clas:
                if c_id not in merged_clas:
                    merged_clas.append(c_id)
            item_dict["clasifications"] = merged_clas
            items_list.append(item_dict)

        return items_list

    @classmethod
    def get_items(cls):
        try:
            rows = db.execute(
                text(f"SELECT * FROM sp_get_items() WHERE {cls.EXCLUDE_CUSTOM_CONDITION}")
            ).fetchall()
            return cls._build_items_response(rows)
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def get_itembyId(cls, id_item):
        try:
            rows = db.execute(
                text("SELECT * FROM sp_get_item_by_id(:id_item)"),
                {"id_item": int(id_item)}
            ).fetchall()
            return cls._build_items_response(rows)
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def get_itemsByCategory(cls, category, clasification):
        try:
            cat_int = int(category)
            clas_int = int(clasification)

            # En la BD: category = Sección (0: Ambos/Unisex, 1: Hombre, 2: Mujer, 3: Niños)
            #           clasification = Categoría (1: Camisetas, 2: Sudadera, 3: Croptop, 4: Sueter, 7: Accesorios...)
            # Si cat_int > 2 y clas_int <= 2, vinieron invertidos (prenda primero, género después)
            if cat_int > 2 and clas_int <= 2:
                p_cat, p_clas = clas_int, cat_int
            else:
                p_cat, p_clas = cat_int, clas_int

            def run_query(c_val, cl_val):
                # Los artículos con category = 0 (Ambos / Unisex) aparecen tanto en Hombre (1) como en Mujer (2)
                if c_val in (1, 2):
                    cat_cond = "(i.category = :category OR i.category = 0)"
                else:
                    cat_cond = "i.category = :category"

                sql = f"""
                    SELECT i.id_item, i.name, i.description, i.image, i.price, i.clasification, i.category, i.status_item
                    FROM items i
                    WHERE {cat_cond}
                      AND (
                        i.clasification = :clasification
                        OR EXISTS (
                            SELECT 1 FROM item_clasifications ic
                            WHERE ic.id_item = i.id_item AND ic.id_clasification = :clasification
                        )
                      )
                      AND {cls.EXCLUDE_CUSTOM_ALIAS_CONDITION}
                    ORDER BY i.id_item DESC
                """
                return db.execute(text(sql), {"category": c_val, "clasification": cl_val}).fetchall()

            rows = run_query(p_cat, p_clas)

            # Si no devolvió nada y los parámetros son distintos, intentar en orden alterno
            if not rows and p_cat != p_clas:
                alt_rows = run_query(p_clas, p_cat)
                if alt_rows:
                    rows = alt_rows

            return cls._build_items_response(rows)
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def get_items_by_category_only(cls, category):
        try:
            cat_int = int(category)
            if cat_int in (1, 2):
                cat_cond = "(category = :category OR category = 0)"
            else:
                cat_cond = "category = :category"
            rows = db.execute(
                text(f"SELECT id_item, name, description, image, price, clasification, category, status_item FROM items WHERE {cat_cond} AND {cls.EXCLUDE_CUSTOM_CONDITION} ORDER BY id_item DESC"),
                {"category": cat_int}
            ).fetchall()
            return cls._build_items_response(rows)
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def get_items_by_clasification_only(cls, clasification):
        try:
            clas_int = int(clasification)
            rows = db.execute(
                text(f"""
                    SELECT i.id_item, i.name, i.description, i.image, i.price, i.clasification, i.category, i.status_item
                    FROM items i
                    WHERE (
                        i.clasification = :clasification
                        OR EXISTS (
                            SELECT 1 FROM item_clasifications ic
                            WHERE ic.id_item = i.id_item AND ic.id_clasification = :clasification
                        )
                    )
                      AND {cls.EXCLUDE_CUSTOM_ALIAS_CONDITION}
                    ORDER BY i.id_item DESC
                """),
                {"clasification": clas_int}
            ).fetchall()
            return cls._build_items_response(rows)
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def _normalize_clasifications(cls, primary_clasification, clasifications):
        result = []
        if isinstance(clasifications, list):
            for c in clasifications:
                try:
                    cid = int(c)
                    if cid not in result:
                        result.append(cid)
                except (TypeError, ValueError):
                    continue
        if not result and primary_clasification is not None:
            result.append(int(primary_clasification))
        return result

    @classmethod
    def add_item(cls, item, images=None, clasifications=None):
        try:
            clean_images = []
            if images and isinstance(images, list):
                clean_images = [img.strip() for img in images if isinstance(img, str) and img.strip()][:5]

            # La primera imagen es la imagen principal
            primary_image = clean_images[0] if clean_images else item.image
            clean_clasifications = cls._normalize_clasifications(item.clasification, clasifications)
            primary_clas = clean_clasifications[0] if clean_clasifications else int(item.clasification)

            db.execute(
                text("CALL sp_add_item(:name, :description, :image, :price, :clasification, :category)"),
                {
                    "name":          item.name,
                    "description":   item.description,
                    "image":         primary_image,
                    "price":         item.price,
                    "clasification": primary_clas,
                    "category":      item.category,
                }
            )

            # Obtener el id_item recién insertado
            new_id = db.execute(text("SELECT max(id_item) FROM items")).scalar()

            # Insertar categorías múltiples en item_clasifications
            if new_id:
                for c_id in clean_clasifications:
                    db.execute(
                        text("""
                            INSERT INTO item_clasifications (id_item, id_clasification)
                            VALUES (:id_item, :id_clasification)
                            ON CONFLICT DO NOTHING
                        """),
                        {"id_item": new_id, "id_clasification": c_id}
                    )

            # Insertar en item_images (máximo 5)
            if new_id:
                if not clean_images and primary_image:
                    clean_images = [primary_image]

                for idx, img_url in enumerate(clean_images[:5]):
                    db.execute(
                        text("""
                            INSERT INTO item_images (id_item, image_url, position, is_primary)
                            VALUES (:id_item, :image_url, :pos, :is_prim)
                        """),
                        {
                            "id_item": new_id,
                            "image_url": img_url,
                            "pos": idx + 1,
                            "is_prim": (idx == 0)
                        }
                    )

            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def update_item(cls, item, images=None, clasifications=None):
        try:
            clean_images = []
            if images and isinstance(images, list):
                clean_images = [img.strip() for img in images if isinstance(img, str) and img.strip()][:5]

            # La primera imagen es la imagen principal
            primary_image = clean_images[0] if clean_images else item.image
            clean_clasifications = cls._normalize_clasifications(item.clasification, clasifications)
            primary_clas = clean_clasifications[0] if clean_clasifications else int(item.clasification)

            db.execute(
                text("CALL sp_update_item(:id_item, :name, :description, :image, :price, :clasification, :category)"),
                {
                    "id_item":       item.id_item,
                    "name":          item.name,
                    "description":   item.description,
                    "image":         primary_image,
                    "price":         item.price,
                    "clasification": primary_clas,
                    "category":      item.category,
                }
            )

            # Sincronizar múltiples categorías en item_clasifications
            if clean_clasifications:
                db.execute(text("DELETE FROM item_clasifications WHERE id_item = :id"), {"id": item.id_item})
                for c_id in clean_clasifications:
                    db.execute(
                        text("""
                            INSERT INTO item_clasifications (id_item, id_clasification)
                            VALUES (:id_item, :id_clasification)
                            ON CONFLICT DO NOTHING
                        """),
                        {"id_item": item.id_item, "id_clasification": c_id}
                    )

            # Actualizar tabla item_images si se enviaron imágenes
            if clean_images or images is not None:
                db.execute(text("DELETE FROM item_images WHERE id_item = :id"), {"id": item.id_item})
                if not clean_images and primary_image:
                    clean_images = [primary_image]

                for idx, img_url in enumerate(clean_images[:5]):
                    db.execute(
                        text("""
                            INSERT INTO item_images (id_item, image_url, position, is_primary)
                            VALUES (:id_item, :image_url, :pos, :is_prim)
                        """),
                        {
                            "id_item": item.id_item,
                            "image_url": img_url,
                            "pos": idx + 1,
                            "is_prim": (idx == 0)
                        }
                    )

            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def delete_item(cls, item):
        try:
            db.execute(
                text("CALL sp_delete_item(:id_item)"),
                {"id_item": item.id_item}
            )
            db.commit()
            return 1
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def get_categories(cls):
        try:
            rows = db.execute(text(f"""
                SELECT 
                    c.id_clasification,
                    c.name,
                    COUNT(DISTINCT i.id_item) AS items_count
                FROM clasification c
                LEFT JOIN item_clasifications ic ON ic.id_clasification = c.id_clasification
                LEFT JOIN items i
                    ON (i.id_item = ic.id_item OR i.clasification = c.id_clasification)
                   AND {cls.EXCLUDE_CUSTOM_ALIAS_CONDITION}
                GROUP BY c.id_clasification, c.name
                ORDER BY c.id_clasification ASC
            """)).fetchall()

            categories_list = []
            for row in rows:
                categories_list.append({
                    "id_clasification": row[0],
                    "name": row[1],
                    "items_count": int(row[2])
                })

            return categories_list
        except Exception as ex:
            raise Exception(ex)

    @classmethod
    def add_category(cls, name):
        try:
            clean_name = str(name).strip()
            if not clean_name:
                raise ValueError("El nombre de la categoría es requerido.")

            row = db.execute(
                text("INSERT INTO clasification (name) VALUES (:name) RETURNING id_clasification, name"),
                {"name": clean_name}
            ).fetchone()
            db.commit()

            return {
                "id_clasification": row[0],
                "name": row[1],
                "items_count": 0
            }
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def update_category(cls, id_clasification, name):
        try:
            clean_name = str(name).strip()
            if not clean_name:
                raise ValueError("El nombre de la categoría es requerido.")

            row = db.execute(
                text("UPDATE clasification SET name = :name WHERE id_clasification = :id RETURNING id_clasification, name"),
                {"name": clean_name, "id": int(id_clasification)}
            ).fetchone()
            db.commit()

            if row:
                count = db.execute(
                    text(f"""
                        SELECT COUNT(DISTINCT i.id_item)
                        FROM items i
                        WHERE (
                            i.clasification = :id
                            OR EXISTS (SELECT 1 FROM item_clasifications ic WHERE ic.id_item = i.id_item AND ic.id_clasification = :id)
                        )
                          AND {cls.EXCLUDE_CUSTOM_ALIAS_CONDITION}
                    """),
                    {"id": int(id_clasification)}
                ).scalar() or 0
                return {
                    "id_clasification": row[0],
                    "name": row[1],
                    "items_count": int(count)
                }
            return None
        except Exception as ex:
            db.rollback()
            raise Exception(ex)

    @classmethod
    def delete_category(cls, id_clasification):
        try:
            # Validar si tiene artículos asociados (en columna principal o tabla muchos-a-muchos)
            count = db.execute(
                text("""
                    SELECT COUNT(DISTINCT id_item) FROM (
                        SELECT id_item FROM items WHERE clasification = :id
                        UNION
                        SELECT id_item FROM item_clasifications WHERE id_clasification = :id
                    ) AS assoc
                """),
                {"id": int(id_clasification)}
            ).scalar() or 0

            if count > 0:
                raise ValueError(f"No se puede eliminar la categoría porque tiene {count} artículo(s) asociado(s). Reasigna o elimina los artículos antes de borrarla.")

            row = db.execute(
                text("DELETE FROM clasification WHERE id_clasification = :id RETURNING id_clasification"),
                {"id": int(id_clasification)}
            ).fetchone()
            db.commit()

            return 1 if row else 0
        except Exception as ex:
            db.rollback()
            raise Exception(ex)