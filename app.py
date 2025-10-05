import psycopg2
import pandas as pd
import os
from contextlib import contextmanager
import streamlit as st

class DatabaseManager:
    def __init__(self):
        self.connection_params = {
            'host': os.getenv('PGHOST', 'localhost'),
            'database': os.getenv('PGDATABASE', 'excavator_db'),
            'user': os.getenv('PGUSER', 'postgres'),
            'password': os.getenv('PGPASSWORD', ''),
            'port': os.getenv('PGPORT', '5432')
        }
        
        # Alternative: Use DATABASE_URL if provided
        self.database_url = os.getenv('DATABASE_URL')
        
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        conn = None
        try:
            if self.database_url:
                conn = psycopg2.connect(self.database_url)
            else:
                conn = psycopg2.connect(**self.connection_params)
            yield conn
        except psycopg2.Error as e:
            if conn:
                conn.rollback()
            st.error(f"Database connection error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def initialize_database(self):
        """Create tables if they don't exist"""
        create_table_query = """
        CREATE TABLE IF NOT EXISTS excavator_records (
            id SERIAL PRIMARY KEY,
            vehicle VARCHAR(100) NOT NULL,
            date DATE NOT NULL,
            starting_reading DECIMAL(10,1) NOT NULL,
            closing_reading DECIMAL(10,1) NOT NULL,
            breaker_hours DECIMAL(10,1) DEFAULT 0,
            bucket_hours DECIMAL(10,1) DEFAULT 0,
            diesel_filled DECIMAL(10,1) DEFAULT 0,
            advance DECIMAL(10,2) DEFAULT 0,
            shifting_charge DECIMAL(10,2) DEFAULT 0,
            batta DECIMAL(10,2) DEFAULT 0,
            driver_salary DECIMAL(10,2) DEFAULT 0,
            remarks TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE INDEX IF NOT EXISTS idx_vehicle_date ON excavator_records(vehicle, date);
        CREATE INDEX IF NOT EXISTS idx_date ON excavator_records(date);
        """
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(create_table_query)
                conn.commit()
            return True
        except Exception as e:
            st.error(f"Failed to initialize database: {e}")
            return False
    
    def insert_record(self, record_data, username=None, driver_id=None):
        """Insert a new excavator record"""
        insert_query = """
        INSERT INTO excavator_records 
        (vehicle, date, starting_reading, closing_reading, breaker_hours, 
         bucket_hours, diesel_filled, advance, shifting_charge, batta, 
         driver_salary, remarks, created_by, driver_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
        """
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(insert_query, (
                        record_data['vehicle'],
                        record_data['date'],
                        record_data['starting_reading'],
                        record_data['closing_reading'],
                        record_data['breaker_hours'],
                        record_data['bucket_hours'],
                        record_data['diesel_filled'],
                        record_data['advance'],
                        record_data['shifting_charge'],
                        record_data['batta'],
                        record_data['driver_salary'],
                        record_data['remarks'],
                        username,
                        driver_id
                    ))
                    result = cursor.fetchone()
                    record_id = result[0] if result else None
                conn.commit()
            return record_id
        except Exception as e:
            st.error(f"Failed to insert record: {e}")
            return None
    
    def get_all_records(self, start_date=None, end_date=None, vehicle=None):
        """Fetch all records with optional filtering"""
        query = """
        SELECT id, vehicle, date, starting_reading, closing_reading, 
               breaker_hours, bucket_hours, diesel_filled, advance, 
               shifting_charge, batta, driver_salary, remarks, created_at
        FROM excavator_records 
        WHERE 1=1
        """
        params = []
        
        if start_date:
            query += " AND date >= %s"
            params.append(start_date)
        
        if end_date:
            query += " AND date <= %s"
            params.append(end_date)
            
        if vehicle and vehicle != "All Vehicles":
            query += " AND vehicle = %s"
            params.append(vehicle)
            
        query += " ORDER BY date DESC, vehicle"
        
        try:
            with self.get_connection() as conn:
                df = pd.read_sql_query(query, conn, params=params)
            return df
        except Exception as e:
            st.error(f"Failed to fetch records: {e}")
            return pd.DataFrame()
    
    def get_vehicle_list(self):
        """Get list of unique vehicles"""
        query = "SELECT DISTINCT vehicle FROM excavator_records ORDER BY vehicle"
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(query)
                    vehicles = [row[0] for row in cursor.fetchall()]
            return vehicles
        except Exception as e:
            st.error(f"Failed to fetch vehicle list: {e}")
            return []
    
    def get_summary_stats(self, start_date=None, end_date=None):
        """Get summary statistics for the dashboard"""
        query = """
        SELECT 
            vehicle,
            COUNT(*) as total_entries,
            SUM(breaker_hours) as total_breaker_hours,
            SUM(bucket_hours) as total_bucket_hours,
            SUM(diesel_filled) as total_diesel,
            SUM(advance) as total_advance,
            SUM(shifting_charge) as total_shifting,
            SUM(batta) as total_batta,
            SUM(driver_salary) as total_salary,
            AVG(closing_reading - starting_reading) as avg_work_hours,
            MIN(date) as first_date,
            MAX(date) as last_date
        FROM excavator_records 
        WHERE 1=1
        """
        params = []
        
        if start_date:
            query += " AND date >= %s"
            params.append(start_date)
        
        if end_date:
            query += " AND date <= %s"
            params.append(end_date)
            
        query += " GROUP BY vehicle ORDER BY vehicle"
        
        try:
            with self.get_connection() as conn:
                df = pd.read_sql_query(query, conn, params=params)
            return df
        except Exception as e:
            st.error(f"Failed to fetch summary stats: {e}")
            return pd.DataFrame()
    
    def delete_record(self, record_id):
        """Delete a specific record"""
        delete_query = "DELETE FROM excavator_records WHERE id = %s"
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(delete_query, (record_id,))
                    rows_affected = cursor.rowcount
                conn.commit()
            return rows_affected > 0
        except Exception as e:
            st.error(f"Failed to delete record: {e}")
            return False
    
    def update_record(self, record_id, record_data, username=None):
        """Update an existing record"""
        update_query = """
        UPDATE excavator_records 
        SET vehicle=%s, date=%s, starting_reading=%s, closing_reading=%s,
            breaker_hours=%s, bucket_hours=%s, diesel_filled=%s, advance=%s,
            shifting_charge=%s, batta=%s, driver_salary=%s, remarks=%s,
            modified_by=%s, updated_at=CURRENT_TIMESTAMP
        WHERE id=%s
        """
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(update_query, (
                        record_data['vehicle'], record_data['date'],
                        record_data['starting_reading'], record_data['closing_reading'],
                        record_data['breaker_hours'], record_data['bucket_hours'],
                        record_data['diesel_filled'], record_data['advance'],
                        record_data['shifting_charge'], record_data['batta'],
                        record_data['driver_salary'], record_data['remarks'],
                        username,
                        record_id
                    ))
                    rows_affected = cursor.rowcount
                conn.commit()
            return rows_affected > 0
        except Exception as e:
            st.error(f"Failed to update record: {e}")
            return False
