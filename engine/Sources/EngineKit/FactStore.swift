import Foundation
import SQLite3

public struct Fact: Identifiable, Codable, Equatable, Sendable {
    public let id: Int64
    public var subject: String
    public var predicate: String
    public var value: String
    public var source: String
    public var confidence: Double
    public var createdAt: Date
    public var expiresAt: Date?

    public init(id: Int64 = 0, subject: String, predicate: String, value: String,
                source: String = "explicit", confidence: Double = 0.95,
                createdAt: Date = Date(), expiresAt: Date? = nil) {
        self.id = id
        self.subject = subject
        self.predicate = predicate
        self.value = value
        self.source = source
        self.confidence = confidence
        self.createdAt = createdAt
        self.expiresAt = expiresAt
    }
}

public enum FactStoreError: Error, LocalizedError {
    case open(String)
    case sql(String)

    public var errorDescription: String? {
        switch self {
        case .open(let message): return "记忆数据库打开失败：\(message)"
        case .sql(let message): return "记忆数据库错误：\(message)"
        }
    }
}

/// 008：离线结构化事实表；只存显式记忆，不存聊天原文。
public final class FactStore {
    private var db: OpaquePointer?
    private let lock = NSLock()
    private static let transient = unsafeBitCast(-1, to: sqlite3_destructor_type.self)

    public init(path: String) throws {
        var handle: OpaquePointer?
        let flags = SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX
        guard sqlite3_open_v2(path, &handle, flags, nil) == SQLITE_OK else {
            let message = handle.map { String(cString: sqlite3_errmsg($0)) } ?? "unknown"
            sqlite3_close(handle)
            throw FactStoreError.open(message)
        }
        db = handle
        sqlite3_busy_timeout(handle, 2000)
        try migrate()
        #if os(iOS)
        if path != ":memory:" {
            try? FileManager.default.setAttributes(
                [.protectionKey: FileProtectionType.complete],
                ofItemAtPath: path)
        }
        #endif
    }

    deinit { close() }

    public func close() {
        lock.lock()
        if let db { sqlite3_close(db) }
        db = nil
        lock.unlock()
    }

    private func migrate() throws {
        try exec("""
        CREATE TABLE IF NOT EXISTS facts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          subject TEXT NOT NULL,
          predicate TEXT NOT NULL,
          value TEXT NOT NULL,
          source TEXT NOT NULL,
          confidence REAL NOT NULL,
          created_at REAL NOT NULL,
          expires_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_facts_predicate ON facts(predicate);
        """)
    }

    @discardableResult
    public func insert(_ fact: Fact) throws -> Fact {
        lock.lock()
        defer { lock.unlock() }
        let sql = "INSERT INTO facts(subject,predicate,value,source,confidence,created_at,expires_at) VALUES(?,?,?,?,?,?,?);"
        guard let db, let stmt = prepare(db, sql) else { throw FactStoreError.sql("insert prepare") }
        defer { sqlite3_finalize(stmt) }
        bind(stmt, 1, fact.subject)
        bind(stmt, 2, fact.predicate)
        bind(stmt, 3, fact.value)
        bind(stmt, 4, fact.source)
        sqlite3_bind_double(stmt, 5, fact.confidence)
        sqlite3_bind_double(stmt, 6, fact.createdAt.timeIntervalSince1970)
        if let expiresAt = fact.expiresAt {
            sqlite3_bind_double(stmt, 7, expiresAt.timeIntervalSince1970)
        } else {
            sqlite3_bind_null(stmt, 7)
        }
        guard sqlite3_step(stmt) == SQLITE_DONE else { throw FactStoreError.sql(lastError()) }
        return Fact(id: sqlite3_last_insert_rowid(db), subject: fact.subject,
                    predicate: fact.predicate, value: fact.value, source: fact.source,
                    confidence: fact.confidence, createdAt: fact.createdAt,
                    expiresAt: fact.expiresAt)
    }

    public func all(now: Date = Date()) -> [Fact] {
        lock.lock()
        defer { lock.unlock() }
        guard let db else { return [] }
        let sql = "SELECT id,subject,predicate,value,source,confidence,created_at,expires_at FROM facts WHERE expires_at IS NULL OR expires_at > ? ORDER BY id DESC;"
        guard let stmt = prepare(db, sql) else { return [] }
        defer { sqlite3_finalize(stmt) }
        sqlite3_bind_double(stmt, 1, now.timeIntervalSince1970)
        var facts: [Fact] = []
        while sqlite3_step(stmt) == SQLITE_ROW {
            facts.append(readFact(stmt))
        }
        return facts
    }

    public func delete(id: Int64) throws {
        lock.lock()
        defer { lock.unlock() }
        guard let db else { return }
        let sql = "DELETE FROM facts WHERE id = ?;"
        guard let stmt = prepare(db, sql) else { throw FactStoreError.sql("delete prepare") }
        defer { sqlite3_finalize(stmt) }
        sqlite3_bind_int64(stmt, 1, id)
        guard sqlite3_step(stmt) == SQLITE_DONE else { throw FactStoreError.sql(lastError()) }
    }

    public func pruneExpired(now: Date = Date()) throws {
        lock.lock()
        defer { lock.unlock() }
        guard let db else { return }
        let sql = "DELETE FROM facts WHERE expires_at IS NOT NULL AND expires_at <= ?;"
        guard let stmt = prepare(db, sql) else { throw FactStoreError.sql("prune prepare") }
        defer { sqlite3_finalize(stmt) }
        sqlite3_bind_double(stmt, 1, now.timeIntervalSince1970)
        guard sqlite3_step(stmt) == SQLITE_DONE else { throw FactStoreError.sql(lastError()) }
    }

    public func deleteAll() throws {
        try exec("DELETE FROM facts;")
    }

    private func exec(_ sql: String) throws {
        lock.lock()
        defer { lock.unlock() }
        guard let db else { throw FactStoreError.sql("closed") }
        var error: UnsafeMutablePointer<CChar>?
        let rc = sqlite3_exec(db, sql, nil, nil, &error)
        if rc != SQLITE_OK {
            let message = error.map { String(cString: $0) } ?? lastError()
            sqlite3_free(error)
            throw FactStoreError.sql(message)
        }
    }

    private func prepare(_ db: OpaquePointer, _ sql: String) -> OpaquePointer? {
        var stmt: OpaquePointer?
        guard sqlite3_prepare_v2(db, sql, -1, &stmt, nil) == SQLITE_OK else { return nil }
        return stmt
    }

    private func bind(_ stmt: OpaquePointer, _ index: Int32, _ value: String) {
        sqlite3_bind_text(stmt, index, value, -1, Self.transient)
    }

    private func lastError() -> String {
        guard let db else { return "closed" }
        return String(cString: sqlite3_errmsg(db))
    }

    private func readFact(_ stmt: OpaquePointer) -> Fact {
        func text(_ index: Int32) -> String {
            guard let raw = sqlite3_column_text(stmt, index) else { return "" }
            return String(cString: raw)
        }
        let expires = sqlite3_column_type(stmt, 7) == SQLITE_NULL
            ? nil : Date(timeIntervalSince1970: sqlite3_column_double(stmt, 7))
        return Fact(id: sqlite3_column_int64(stmt, 0),
                    subject: text(1), predicate: text(2), value: text(3),
                    source: text(4), confidence: sqlite3_column_double(stmt, 5),
                    createdAt: Date(timeIntervalSince1970: sqlite3_column_double(stmt, 6)),
                    expiresAt: expires)
    }
}
