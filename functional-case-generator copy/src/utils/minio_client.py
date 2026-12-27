"""
MinIO 客户端工具类
用于文件的上传、下载、删除等操作
"""
import base64
import io
import os
import zipfile
from typing import Optional, List, Dict, Any
from urllib.parse import quote
from minio import Minio
from minio.error import S3Error
from src.utils.config import load_settings


def _normalize_object_name(object_name: str) -> str:
    """S3 对象键不应以 / 开头，避免出现 bucket//prefix 与 UI/工具查找不一致。"""
    s = (object_name or "").strip()
    return s.lstrip("/")


def sanitize_s3_prefix(prefix: str) -> str:
    """
    归一化并校验列举前缀：禁止路径穿越与反斜杠。
    返回不含前导斜杠、可为空字符串的前缀。
    """
    p = (prefix or "").strip().replace("\\", "/").lstrip("/")
    parts = [x for x in p.split("/") if x != ""]
    for seg in parts:
        if seg == "..":
            raise ValueError("prefix 不允许包含路径段 '..'")
    return "/".join(parts) + ("/" if p.endswith("/") and p else "")


def encode_minio_browser_path_segment(text: str) -> str:
    """将对象键前缀片段编码为 URL-safe Base64（供 GET/Swagger 等仅 ASCII 查询串使用）。"""
    s = (text or "").strip()
    if not s:
        return ""
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")


def decode_minio_browser_path_segment(segment: str) -> str:
    """
    MinIO Console「目录」片段常为 URL-safe Base64（如 stp_demo/ → c3RwX2RlbW8v）。
    解码失败则原样返回（视作普通前缀片段）。
    """
    s = (segment or "").strip().strip("/")
    if not s:
        return ""
    padded = s + "=" * (-len(s) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded)
        text = raw.decode("utf-8")
        return sanitize_s3_prefix(text)
    except Exception:
        return sanitize_s3_prefix(s)


def _object_key_url_path(object_name: str, encode: bool = True) -> str:
    """
    对象键转 URL 路径段。
    encode=True：按路径段百分号编码（上传/下载等 HTTP 场景更稳妥）。
    encode=False：保留 UTF-8 中文等字符，便于 JSON 展示与人工阅读。
    """
    parts = [p for p in object_name.split("/") if p != ""]
    if not encode:
        return "/".join(parts)
    return "/".join(quote(p, safe="") for p in parts)


class MinIOClient:
    """MinIO 客户端封装类"""
    
    def __init__(self):
        """初始化 MinIO 客户端，优先从环境变量读取配置"""
        # 优先从环境变量读取配置，如果没有则从配置文件读取
        self.url = os.getenv("MINIO_URL") or os.getenv("MINIO_SERVER_URL")
        self.visit_url = os.getenv("MINIO_VISIT_URL") or os.getenv("MINIO_PUBLIC_URL")
        self.access_key = os.getenv("MINIO_ACCESS_KEY")
        self.secret_key = os.getenv("MINIO_SECRET_KEY")
        self.bucket = os.getenv("MINIO_BUCKET")
        
        # 如果环境变量未设置，则从配置文件读取
        if not all([self.url, self.access_key, self.secret_key, self.bucket]):
            settings = load_settings()
            minio_config = settings.get("minio", {})
            
            self.url = self.url or minio_config.get("url", "http://127.0.0.1:9000")
            self.visit_url = self.visit_url or minio_config.get("visit_url", self.url)
            self.access_key = self.access_key or minio_config.get("access_key", "minio")
            self.secret_key = self.secret_key or minio_config.get("secret_key", "minio123")
            self.bucket = self.bucket or minio_config.get("bucket", "test-knowledge")
        
        # 初始化 MinIO 客户端
        # 从 URL 中提取主机和端口
        url_parts = self.url.replace("http://", "").replace("https://", "").split(":")
        host = url_parts[0]
        port = int(url_parts[1]) if len(url_parts) > 1 else (9000 if "https" not in self.url else 443)
        secure = "https" in self.url
        
        self.client = Minio(
            f"{host}:{port}",
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=secure
        )
        
        # 确保 bucket 存在
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self):
        """确保 bucket 存在，如果不存在则创建"""
        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
                print(f"✅ 已创建 MinIO bucket: {self.bucket}")
        except S3Error as e:
            print(f"⚠️  检查/创建 bucket 时出错: {str(e)}")
            raise
    
    def upload_file(self, object_name: str, file_data: bytes, content_type: str = "application/octet-stream") -> str:
        """
        上传文件到 MinIO
        
        Args:
            object_name: 对象名称（文件路径）
            file_data: 文件数据（字节）
            content_type: 文件类型，默认为 application/octet-stream
        
        Returns:
            str: 文件的访问 URL
        """
        try:
            object_name = _normalize_object_name(object_name)
            file_obj = io.BytesIO(file_data)
            self.client.put_object(
                self.bucket,
                object_name,
                file_obj,
                length=len(file_data),
                content_type=content_type
            )
            
            # 返回访问 URL（路径段编码，兼容中文文件名）
            url_path = _object_key_url_path(object_name)
            base = self.visit_url.rstrip("/")
            file_url = f"{base}/{self.bucket}/{url_path}"
            print(f"✅ 文件已上传到 MinIO: {object_name}")
            return file_url
        except S3Error as e:
            print(f"❌ 上传文件到 MinIO 失败: {str(e)}")
            raise
    
    def upload_text_file(self, object_name: str, content: str, encoding: str = "utf-8") -> str:
        """
        上传文本文件到 MinIO
        
        Args:
            object_name: 对象名称（文件路径）
            content: 文本内容
            encoding: 编码格式，默认为 utf-8
        
        Returns:
            str: 文件的访问 URL
        """
        file_data = content.encode(encoding)
        content_type = "text/plain"
        
        # 根据文件扩展名设置 content_type
        if object_name.endswith(".md"):
            content_type = "text/markdown"
        elif object_name.endswith(".txt"):
            content_type = "text/plain"
        elif object_name.endswith(".json"):
            content_type = "application/json"
        elif object_name.endswith(".yaml") or object_name.endswith(".yml"):
            content_type = "application/x-yaml"
        
        return self.upload_file(object_name, file_data, content_type)
    
    def download_file(self, object_name: str, bucket: Optional[str] = None) -> bytes:
        """
        从 MinIO 下载文件
        
        Args:
            object_name: 对象名称（文件路径）
            bucket: 桶名；不传则使用配置默认桶
        
        Returns:
            bytes: 文件数据
        """
        try:
            object_name = _normalize_object_name(object_name)
            b = bucket if bucket else self.bucket
            response = self.client.get_object(b, object_name)
            file_data = response.read()
            response.close()
            response.release_conn()
            print(f"✅ 文件已从 MinIO 下载: {object_name}")
            return file_data
        except S3Error as e:
            print(f"❌ 从 MinIO 下载文件失败: {str(e)}")
            raise
    
    def download_text_file(self, object_name: str, encoding: str = "utf-8") -> str:
        """
        从 MinIO 下载文本文件
        
        Args:
            object_name: 对象名称（文件路径）
            encoding: 编码格式，默认为 utf-8
        
        Returns:
            str: 文本内容
        """
        file_data = self.download_file(object_name)
        return file_data.decode(encoding)
    
    def file_exists(self, object_name: str) -> bool:
        """
        检查文件是否存在
        
        Args:
            object_name: 对象名称（文件路径）
        
        Returns:
            bool: 文件是否存在
        """
        try:
            object_name = _normalize_object_name(object_name)
            self.client.stat_object(self.bucket, object_name)
            return True
        except S3Error:
            return False
    
    def delete_file(self, object_name: str) -> bool:
        """
        删除文件
        
        Args:
            object_name: 对象名称（文件路径）
        
        Returns:
            bool: 是否删除成功
        """
        try:
            object_name = _normalize_object_name(object_name)
            self.client.remove_object(self.bucket, object_name)
            print(f"✅ 文件已从 MinIO 删除: {object_name}")
            return True
        except S3Error as e:
            print(f"❌ 从 MinIO 删除文件失败: {str(e)}")
            return False
    
    def get_file_url(
        self,
        object_name: str,
        bucket: Optional[str] = None,
        *,
        encode_path: bool = True,
    ) -> str:
        """
        获取文件的访问 URL：visit_url/bucket/object_key_path
        
        Args:
            object_name: 对象名称（文件路径，不含桶名）
            bucket: 桶名；不传则使用配置默认桶
            encode_path: 是否对路径段做百分号编码；列举接口等展示场景可传 False 保留中文
        
        Returns:
            str: 文件的访问 URL
        """
        object_name = _normalize_object_name(object_name)
        url_path = _object_key_url_path(object_name, encode=encode_path)
        base = self.visit_url.rstrip("/")
        bkt = (bucket or self.bucket or "").strip()
        return f"{base}/{bkt}/{url_path}"
    
    def list_files(self, prefix: str = "", bucket: Optional[str] = None) -> List[str]:
        """
        列出指定前缀的所有文件
        
        Args:
            prefix: 文件路径前缀（例如：ui_test_reports/20251219_144756/）
            bucket: 桶名；不传则使用配置默认桶
        
        Returns:
            List[str]: 文件对象名称列表
        """
        try:
            b = bucket if bucket else self.bucket
            objects = self.client.list_objects(b, prefix=prefix, recursive=True)
            names: List[str] = []
            for obj in objects:
                name = obj.object_name
                if name.endswith("/"):
                    sz = getattr(obj, "size", None) or 0
                    if sz == 0:
                        continue
                names.append(name)
            return names
        except S3Error as e:
            print(f"❌ 列出 MinIO 文件失败: {str(e)}")
            raise

    def write_bucket_prefix_zip(
        self,
        zip_path: str,
        prefix: str,
        *,
        bucket: Optional[str] = None,
        max_objects: int = 10000,
        max_uncompressed_bytes: int = 500 * 1024 * 1024,
    ) -> Dict[str, Any]:
        """
        将某一桶下指定前缀下的所有对象打成 zip，写入 zip_path。
        zip 内相对路径为 object_name 去掉列举前缀后的部分。
        
        Raises:
            ValueError: prefix 非法、无对象或超过上限
        """
        norm_prefix = sanitize_s3_prefix(prefix)
        if norm_prefix and not norm_prefix.endswith("/"):
            norm_prefix = norm_prefix + "/"
        b = bucket if bucket else self.bucket
        file_list = self.list_files(norm_prefix, bucket=b)
        if not file_list:
            raise ValueError(f"前缀下无对象: bucket={b!r} prefix={norm_prefix!r}")
        if len(file_list) > max_objects:
            raise ValueError(
                f"对象数量 {len(file_list)} 超过上限 {max_objects}，请缩小 prefix 或调大上限"
            )
        total_plain = 0
        written = 0
        prefix_len = len(norm_prefix)
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for object_name in file_list:
                data = self.download_file(object_name, bucket=b)
                total_plain += len(data)
                if total_plain > max_uncompressed_bytes:
                    raise ValueError(
                        f"解压前总大小超过上限 {max_uncompressed_bytes} 字节，已中止以防内存风险"
                    )
                arcname = object_name[prefix_len:] if object_name.startswith(norm_prefix) else object_name
                arcname = arcname.lstrip("/")
                if not arcname:
                    arcname = object_name.replace("/", "_")
                zipf.writestr(arcname, data)
                written += 1
        return {
            "bucket": b,
            "prefix": norm_prefix,
            "object_count": written,
            "uncompressed_bytes": total_plain,
        }


# 全局单例实例
_minio_client: Optional[MinIOClient] = None


def get_minio_client() -> MinIOClient:
    """获取 MinIO 客户端单例"""
    global _minio_client
    if _minio_client is None:
        _minio_client = MinIOClient()
    return _minio_client

