#!/usr/bin/env python3
"""Setup script for cli-anything-openbot."""

from setuptools import setup, find_namespace_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="cli-anything-openbot",
    version="1.0.0",
    description="Agent-native CLI for OpenBot workspace",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="CLI-Anything Generator",
    url="https://github.com/HKUDS/CLI-Anything",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    namespace_packages=["cli_anything"],
    include_package_data=True,
    package_data={
        "cli_anything.openbot": [
            "skills/**/SKILL.md",
            "utils/repl_skin.py",
        ],
    },
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0",
        "prompt_toolkit>=3.0",
    ],
    extras_require={
        "acp": ["websockets>=12.0"],
        "dev": ["pytest>=7.0", "pytest-asyncio>=0.21"],
    },
    entry_points={
        "console_scripts": [
            "cli-anything-openbot = cli_anything.openbot.openbot_cli:cli",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: Apache Software License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    keywords="cli-anything openbot ai-agents acp",
)