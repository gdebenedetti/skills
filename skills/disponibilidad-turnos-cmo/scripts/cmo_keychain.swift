import Foundation
import Security

let args = CommandLine.arguments
if args.count != 4 {
    fputs("usage error\n", stderr)
    exit(2)
}

let action = args[1]
let service = args[2]
let account = args[3]
let query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: service,
    kSecAttrAccount as String: account
]

if action == "store" {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard !data.isEmpty else {
        fputs("empty value\n", stderr)
        exit(2)
    }

    var item = query
    item[kSecValueData as String] = data
    item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly

    var status = SecItemAdd(item as CFDictionary, nil)
    if status == errSecDuplicateItem {
        status = SecItemUpdate(query as CFDictionary, [kSecValueData as String: data] as CFDictionary)
    }
    guard status == errSecSuccess else {
        fputs("keychain status \(status)\n", stderr)
        exit(1)
    }
    print("stored")
} else if action == "read" {
    var item = query
    item[kSecReturnData as String] = true
    item[kSecMatchLimit as String] = kSecMatchLimitOne

    var result: CFTypeRef?
    let status = SecItemCopyMatching(item as CFDictionary, &result)
    guard status == errSecSuccess, let data = result as? Data else {
        fputs("keychain status \(status)\n", stderr)
        exit(1)
    }
    FileHandle.standardOutput.write(data)
} else {
    fputs("invalid action\n", stderr)
    exit(2)
}
