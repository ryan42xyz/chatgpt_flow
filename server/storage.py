"""
Append-only storage for timeline events
Uses SQLite for persistence
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any


class Storage:
    """Append-only storage for timeline events"""
    
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self._init_db()
    
    def _init_db(self):
        """Initialize database schema"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # Conversations table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Events table (append-only)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                turn_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                event_type TEXT NOT NULL,
                text TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
            )
        ''')
        
        # Raw turns table (append-only)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS raw_turns (
                turn_id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
            )
        ''')
        
        # Indexes
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_events_conversation 
            ON events(conversation_id)
        ''')
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_events_turn 
            ON events(conversation_id, turn_id)
        ''')
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_raw_turns_conversation 
            ON raw_turns(conversation_id)
        ''')
        
        conn.commit()
        conn.close()
    
    def ingest_events(self, conversation_id: str, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Ingest events (append-only)"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # Ensure conversation exists
        cursor.execute('''
            INSERT OR IGNORE INTO conversations (conversation_id, created_at, updated_at)
            VALUES (?, ?, ?)
        ''', (conversation_id, datetime.now().isoformat(), datetime.now().isoformat()))
        
        # Update conversation timestamp
        cursor.execute('''
            UPDATE conversations SET updated_at = ? WHERE conversation_id = ?
        ''', (datetime.now().isoformat(), conversation_id))
        
        stored_events = []
        for event in events:
            event_id = event.get('event_id') or f"event_{datetime.now().timestamp()}_{len(stored_events)}"
            
            cursor.execute('''
                INSERT OR IGNORE INTO events 
                (event_id, conversation_id, turn_id, role, event_type, text, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                event_id,
                conversation_id,
                event.get('turn_id', 0),
                event.get('role', 'unknown'),
                event.get('event_type', 'unresolved'),
                event.get('text', ''),
                event.get('status', 'open')
            ))
            
            if cursor.rowcount > 0:
                stored_events.append(event)
        
        conn.commit()
        conn.close()
        return stored_events
    
    def get_events(self, conversation_id: str) -> List[Dict[str, Any]]:
        """Get all events for a conversation"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT event_id, turn_id, role, event_type, text, status, created_at
            FROM events
            WHERE conversation_id = ?
            ORDER BY turn_id, created_at
        ''', (conversation_id,))
        
        events = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return events
    
    def store_raw_turns(self, conversation_id: str, turns: List[Dict[str, Any]]):
        """Store raw conversation turns (append-only)"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # Ensure conversation exists
        cursor.execute('''
            INSERT OR IGNORE INTO conversations (conversation_id, created_at, updated_at)
            VALUES (?, ?, ?)
        ''', (conversation_id, datetime.now().isoformat(), datetime.now().isoformat()))
        
        for turn in turns:
            cursor.execute('''
                INSERT INTO raw_turns (conversation_id, role, raw_text, timestamp)
                VALUES (?, ?, ?, ?)
            ''', (
                conversation_id,
                turn.get('role', 'unknown'),
                turn.get('raw_text', ''),
                turn.get('timestamp', datetime.now().isoformat())
            ))
        
        conn.commit()
        conn.close()
    
    def get_raw_turns(self, conversation_id: str) -> List[Dict[str, Any]]:
        """Get raw turns for a conversation"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT turn_id, role, raw_text, timestamp
            FROM raw_turns
            WHERE conversation_id = ?
            ORDER BY turn_id
        ''', (conversation_id,))
        
        turns = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return turns


