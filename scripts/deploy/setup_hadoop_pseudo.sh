#!/usr/bin/env bash
# =============================================================
# scripts/deploy/setup_hadoop_pseudo.sh
# =============================================================
# Sets up Hadoop in pseudo-distributed mode on Ubuntu/WSL2.
# This enables testing with a real YARN ResourceManager.
#
# Usage (inside WSL2):
#   chmod +x setup_hadoop_pseudo.sh
#   ./setup_hadoop_pseudo.sh
#
# After setup, start with:
#   $HADOOP_HOME/sbin/start-dfs.sh
#   $HADOOP_HOME/sbin/start-yarn.sh
# =============================================================

set -euo pipefail

HADOOP_VERSION="3.3.6"
HADOOP_URL="https://downloads.apache.org/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz"
INSTALL_DIR="/opt/hadoop"
JAVA_HOME_DEFAULT="/usr/lib/jvm/java-11-openjdk-amd64"

echo "════════════════════════════════════════════"
echo "  Hadoop ${HADOOP_VERSION} Pseudo-Distributed Setup"
echo "════════════════════════════════════════════"

# ─── Prerequisites ─────────────────────────────────────────
echo "[1/7] Installing Java 11 and SSH..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    openjdk-11-jdk \
    openssh-server \
    openssh-client \
    wget \
    curl

# SSH without password (required by Hadoop)
if [ ! -f ~/.ssh/id_rsa ]; then
    ssh-keygen -t rsa -P "" -f ~/.ssh/id_rsa
fi
cat ~/.ssh/id_rsa.pub >> ~/.ssh/authorized_keys
chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys
sudo service ssh start

# ─── Download Hadoop ────────────────────────────────────────
echo "[2/7] Downloading Hadoop ${HADOOP_VERSION}..."
if [ ! -d "${INSTALL_DIR}/hadoop-${HADOOP_VERSION}" ]; then
    sudo mkdir -p "$INSTALL_DIR"
    wget -q --show-progress "$HADOOP_URL" -O /tmp/hadoop.tar.gz
    sudo tar -xzf /tmp/hadoop.tar.gz -C "$INSTALL_DIR"
    rm /tmp/hadoop.tar.gz
fi

HADOOP_HOME="${INSTALL_DIR}/hadoop-${HADOOP_VERSION}"

# ─── Environment ────────────────────────────────────────────
echo "[3/7] Setting environment variables..."
cat >> ~/.bashrc << EOF

# ── Hadoop ────────────────────────────────────────────────
export JAVA_HOME=${JAVA_HOME_DEFAULT}
export HADOOP_HOME=${HADOOP_HOME}
export HADOOP_CONF_DIR=\$HADOOP_HOME/etc/hadoop
export PATH=\$PATH:\$HADOOP_HOME/bin:\$HADOOP_HOME/sbin
export HADOOP_OPTS="-Djava.library.path=\$HADOOP_HOME/lib/native"
EOF
source ~/.bashrc
export JAVA_HOME=${JAVA_HOME_DEFAULT}
export HADOOP_HOME="${HADOOP_HOME}"

# ─── Configure hadoop-env.sh ────────────────────────────────
echo "[4/7] Configuring hadoop-env.sh..."
sed -i "s|# export JAVA_HOME=|export JAVA_HOME=${JAVA_HOME_DEFAULT}|" \
    "${HADOOP_HOME}/etc/hadoop/hadoop-env.sh"

# ─── Configure core-site.xml ────────────────────────────────
echo "[5/7] Writing core-site.xml..."
cat > "${HADOOP_HOME}/etc/hadoop/core-site.xml" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property>
    <name>fs.defaultFS</name>
    <value>hdfs://localhost:9000</value>
  </property>
  <property>
    <name>hadoop.tmp.dir</name>
    <value>/tmp/hadoop-${user.name}</value>
  </property>
</configuration>
EOF

# ─── Configure hdfs-site.xml ────────────────────────────────
cat > "${HADOOP_HOME}/etc/hadoop/hdfs-site.xml" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property>
    <name>dfs.replication</name>
    <value>1</value>
  </property>
  <property>
    <name>dfs.namenode.name.dir</name>
    <value>/tmp/hadoop/dfs/name</value>
  </property>
  <property>
    <name>dfs.datanode.data.dir</name>
    <value>/tmp/hadoop/dfs/data</value>
  </property>
</configuration>
EOF

# ─── Configure yarn-site.xml ────────────────────────────────
cat > "${HADOOP_HOME}/etc/hadoop/yarn-site.xml" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property>
    <name>yarn.nodemanager.aux-services</name>
    <value>mapreduce_shuffle</value>
  </property>
  <property>
    <name>yarn.nodemanager.aux-services.mapreduce.shuffle.class</name>
    <value>org.apache.hadoop.mapred.ShuffleHandler</value>
  </property>
  <property>
    <name>yarn.resourcemanager.hostname</name>
    <value>localhost</value>
  </property>
  <property>
    <name>yarn.resourcemanager.webapp.address</name>
    <value>0.0.0.0:8088</value>
  </property>
  <property>
    <name>yarn.nodemanager.vmem-check-enabled</name>
    <value>false</value>
  </property>
</configuration>
EOF

# ─── Configure mapred-site.xml ──────────────────────────────
cat > "${HADOOP_HOME}/etc/hadoop/mapred-site.xml" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property>
    <name>mapreduce.framework.name</name>
    <value>yarn</value>
  </property>
  <property>
    <name>mapreduce.application.classpath</name>
    <value>$HADOOP_MAPRED_HOME/share/hadoop/mapreduce/*:$HADOOP_MAPRED_HOME/share/hadoop/mapreduce/lib/*</value>
  </property>
</configuration>
EOF

# ─── Format HDFS ────────────────────────────────────────────
echo "[6/7] Formatting HDFS NameNode..."
"${HADOOP_HOME}/bin/hdfs" namenode -format -nonInteractive 2>/dev/null || true

# ─── Start Hadoop ───────────────────────────────────────────
echo "[7/7] Starting Hadoop services..."
"${HADOOP_HOME}/sbin/start-dfs.sh"
"${HADOOP_HOME}/sbin/start-yarn.sh"

echo ""
echo "════════════════════════════════════════════"
echo "  ✅ Hadoop setup complete!"
echo ""
echo "  HDFS NameNode UI:       http://localhost:9870"
echo "  YARN ResourceManager:   http://localhost:8088"
echo "  YARN REST API:          http://localhost:8088/ws/v1/cluster/metrics"
echo ""
echo "  Now update .env:"
echo "    YARN_RM_HOST=localhost"
echo "    YARN_RM_PORT=8088"
echo ""
echo "  Run a test job:"
echo "    hadoop jar ${HADOOP_HOME}/share/hadoop/mapreduce/hadoop-mapreduce-examples-*.jar pi 4 100"
echo "════════════════════════════════════════════"
