"""产品管理器：用于根据产品配置拉取 Git 代码"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, List

from src.utils.config import load_settings

logger = logging.getLogger(__name__)


class ProductManager:
    """产品管理器，用于管理不同产品的 Git 仓库"""
    
    def __init__(self, base_dir: Optional[Path] = None):
        """
        初始化产品管理器
        
        Args:
            base_dir: 基础目录，产品代码将拉取到此目录下。如果为 None，使用项目根目录
        """
        if base_dir is None:
            # 默认使用项目根目录
            base_dir = Path(__file__).resolve().parents[2]
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载产品配置
        self.settings = load_settings()
        self.products = self.settings.get("products", [])
        
        logger.info(f"产品管理器初始化完成，基础目录: {self.base_dir}")
        logger.info(f"已加载 {len(self.products)} 个产品配置")
    
    def get_product_config(self, product_name: str) -> Optional[Dict[str, Any]]:
        """
        根据产品名称获取产品配置
        
        Args:
            product_name: 产品名称
            
        Returns:
            产品配置字典，如果未找到返回 None
        """
        for product in self.products:
            if product.get("name") == product_name:
                return product
        return None
    
    def get_product_dir(self, product_name: str) -> Path:
        """
        获取产品的目录路径
        
        Args:
            product_name: 产品名称
            
        Returns:
            产品目录路径
        """
        product_config = self.get_product_config(product_name)
        # 检查 output_dir 是否存在且非空
        output_dir = product_config.get("output_dir") if product_config else None
        if output_dir and output_dir.strip():
            # 如果配置了 output_dir 且非空，使用配置的目录
            return self.base_dir / output_dir.strip()
        else:
            # 否则使用产品名称作为目录名
            return self.base_dir / product_name
    
    def clone_or_update_product(self, product_name: str) -> Optional[Path]:
        """
        拉取或更新产品的 Git 代码
        
        Args:
            product_name: 产品名称
            
        Returns:
            产品代码目录路径，如果失败返回 None
        """
        product_config = self.get_product_config(product_name)
        if not product_config:
            logger.error(f"未找到产品配置: {product_name}")
            return None
        
        # 检查是否启用自动拉取
        if not product_config.get("auto_clone", True):
            logger.info(f"产品 {product_name} 未启用自动拉取，跳过")
            return self.get_product_dir(product_name)
        
        git_url = product_config.get("git_url")
        if not git_url:
            logger.error(f"产品 {product_name} 未配置 git_url")
            return None
        
        git_branch = product_config.get("git_branch", "main")
        git_username = product_config.get("git_username") or product_config.get("username")
        git_token = product_config.get("git_token") or product_config.get("token") or product_config.get("git_password")
        
        # 获取产品目录
        product_dir = self.get_product_dir(product_name)
        
        logger.info(f"开始拉取产品代码: {product_name}")
        logger.info(f"  Git URL: {git_url}")
        logger.info(f"  分支: {git_branch}")
        logger.info(f"  目标目录: {product_dir}")
        
        try:
            # 提取仓库名称
            repo_name = git_url.rstrip("/").split("/")[-1].replace(".git", "")
            
            # 如果配置了 output_dir 且非空，仓库目录就是产品目录本身
            # 否则，仓库直接 clone 到产品目录（不嵌套）
            output_dir = product_config.get("output_dir")
            if output_dir and output_dir.strip():
                # 使用配置的 output_dir，仓库直接 clone 到这个目录
                repo_dir = product_dir
            else:
                # 直接使用产品目录，不嵌套仓库名称
                # 这样 AI_JinCheng 产品会 clone 到 AI_JinCheng 目录，而不是 AI_JinCheng/AI_JinCheng
                repo_dir = product_dir
            
            # 优先尝试历史 GitManager（若项目中存在），否则回退到内置 git subprocess 实现
            git_manager_cls = self._resolve_git_manager_cls()
            if git_manager_cls is not None:
                git_manager = git_manager_cls(
                    repo_url=git_url,
                    token=git_token,
                    username=git_username,
                    branch=git_branch,
                    work_dir=str(repo_dir.parent),
                )
                git_manager.repo_dir = repo_dir
                if repo_dir.exists() and not (repo_dir / ".git").exists():
                    logger.warning(f"目录已存在但不是 Git 仓库，删除: {repo_dir}")
                    import shutil
                    shutil.rmtree(repo_dir)
                if git_manager.clone_or_update():
                    logger.info(f"✅ 产品代码拉取成功: {product_name} -> {git_manager.repo_dir}")
                    return git_manager.repo_dir
                logger.error(f"❌ 产品代码拉取失败: {product_name}")
                return None

            logger.warning("未找到 src.utils.git_manager，使用 subprocess git 兜底实现")
            return self._clone_or_update_with_git(
                repo_url=git_url,
                repo_dir=repo_dir,
                branch=git_branch,
                username=git_username,
                token=git_token,
            )
        except Exception as e:
            logger.error(f"❌ 拉取产品代码时发生异常: {product_name}, 错误: {e}")
            return None
    
    def list_products(self) -> List[str]:
        """
        列出所有配置的产品名称
        
        Returns:
            产品名称列表
        """
        return [product.get("name") for product in self.products if product.get("name")]
    
    def ensure_product_code(self, product_name: str) -> Optional[Path]:
        """
        确保产品代码已拉取（如果未拉取则拉取）
        
        Args:
            product_name: 产品名称
            
        Returns:
            产品代码目录路径，如果失败返回 None
        """
        product_config = self.get_product_config(product_name)
        if not product_config:
            logger.error(f"未找到产品配置: {product_name}")
            return None
        
        product_dir = self.get_product_dir(product_name)
        git_url = product_config.get("git_url", "")
        repo_name = git_url.rstrip("/").split("/")[-1].replace(".git", "") if git_url else None
        
        # 确定代码目录
        output_dir = product_config.get("output_dir")
        if output_dir and output_dir.strip():
            # 如果配置了 output_dir 且非空，仓库直接 clone 到这个目录
            code_dir = product_dir
        else:
            # 否则，直接使用产品目录（不嵌套仓库名称）
            code_dir = product_dir
        
        # 检查是否已经是 Git 仓库
        if code_dir.exists() and (code_dir / ".git").exists():
            logger.info(f"产品代码已存在: {product_name} -> {code_dir}")
            return code_dir
        
        # 如果不存在或不是 Git 仓库，则拉取
        return self.clone_or_update_product(product_name)
    
    def _extract_repo_name(self, product_name: str) -> Optional[str]:
        """
        从产品配置中提取仓库名称
        
        Args:
            product_name: 产品名称
            
        Returns:
            仓库名称，如果无法提取返回 None
        """
        product_config = self.get_product_config(product_name)
        if not product_config:
            return None
        
        git_url = product_config.get("git_url", "")
        if git_url:
            return git_url.rstrip("/").split("/")[-1].replace(".git", "")
        return None

    def _resolve_git_manager_cls(self):
        """动态解析历史 GitManager，避免模块不存在时导入失败。"""
        try:
            from src.utils.git_manager import GitManager  # type: ignore
            return GitManager
        except Exception:
            return None

    def _build_repo_url_with_auth(self, repo_url: str, username: Optional[str], token: Optional[str]) -> str:
        """
        对 http(s) 仓库地址注入认证信息；ssh 地址保持不变。
        """
        if not repo_url.startswith(("http://", "https://")):
            return repo_url
        if not username or not token:
            return repo_url
        protocol, rest = repo_url.split("://", 1)
        return f"{protocol}://{username}:{token}@{rest}"

    def _clone_or_update_with_git(
        self,
        repo_url: str,
        repo_dir: Path,
        branch: str,
        username: Optional[str],
        token: Optional[str],
    ) -> Optional[Path]:
        """
        使用系统 git 进行 clone/pull 的兜底实现。
        """
        auth_repo_url = self._build_repo_url_with_auth(repo_url, username, token)
        try:
            if repo_dir.exists() and (repo_dir / ".git").exists():
                subprocess.run(
                    ["git", "-C", str(repo_dir), "fetch", "--all"],
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                subprocess.run(
                    ["git", "-C", str(repo_dir), "checkout", branch],
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                subprocess.run(
                    ["git", "-C", str(repo_dir), "pull", "--ff-only"],
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                logger.info(f"✅ 产品代码更新成功: {repo_dir}")
                return repo_dir

            if repo_dir.exists():
                import shutil
                shutil.rmtree(repo_dir)

            subprocess.run(
                ["git", "clone", "--branch", branch, auth_repo_url, str(repo_dir)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            logger.info(f"✅ 产品代码克隆成功: {repo_dir}")
            return repo_dir
        except subprocess.CalledProcessError as e:
            logger.error("❌ git 命令执行失败: %s", e.stderr or e.stdout or str(e))
            return None


__all__ = ["ProductManager"]

