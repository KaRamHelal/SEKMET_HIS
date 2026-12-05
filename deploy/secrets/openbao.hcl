ui = false
disable_mlock = true

seal "static" {
  current_key_id = "srx-his-development-v1"
  current_key    = "file:///run/srx-his-openbao-seal/static-seal.key"
}

storage "raft" {
  path    = "/openbao/data"
  node_id = "srx-his-secrets-1"
}

listener "tcp" {
  address         = "0.0.0.0:8200"
  cluster_address = "0.0.0.0:8201"
  tls_disable     = true
}

api_addr     = "http://127.0.0.1:8200"
cluster_addr = "http://127.0.0.1:8201"

audit "file" "srx-his" {
  description = "Persistent SRX-HIS secret access audit"
  options {
    file_path = "/openbao/logs/audit.log"
    log_raw   = "false"
  }
}
