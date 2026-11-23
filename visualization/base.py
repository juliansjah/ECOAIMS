
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
from typing import Any, Dict, List, Optional

def plot_missing_values(df: pd.DataFrame, output_path: str = None) -> str:
    """
    Generate a heatmap or bar chart of missing values.
    
    output_path: path to save the plot (e.g., 'output/missing_values.png')
    """
    if df.empty:
        return None
        
    missing = df.isnull().sum()
    if missing.sum() == 0:
        return None
        
    plt.figure(figsize=(10, 6))
    missing.plot(kind='bar')
    plt.title('Missing Values by Column')
    plt.ylabel('Count')
    plt.xticks(rotation=45)
    plt.tight_layout()
    
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        plt.savefig(output_path)
        plt.close()
        return output_path
    else:
        plt.show()
        return None

def plot_distributions(df: pd.DataFrame, columns: List[str], output_dir: str = "output/images") -> List[str]:
    """
    Generate histograms for selected columns.
    
    columns: list of numeric columns to plot
    output_dir: directory to save plots
    """
    if not columns:
        return []
        
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    
    for col in columns:
        if col not in df.columns:
            continue
            
        plt.figure(figsize=(8, 5))
        df[col].hist(bins=30)
        plt.title(f'Distribution of {col}')
        plt.xlabel(col)
        plt.ylabel('Frequency')
        
        path = os.path.join(output_dir, f'dist_{col}.png')
        plt.savefig(path)
        plt.close()
        paths.append(path)
        
    return paths

def plot_correlation_matrix(df: pd.DataFrame, columns: List[str] = None, output_path: str = None) -> str:
    """
    Generate correlation matrix heatmap.
    
    columns: list of columns to include (numeric only)
    """
    if columns:
        data = df[columns].select_dtypes(include=[np.number])
    else:
        data = df.select_dtypes(include=[np.number])
        
    if data.empty:
        return None
        
    corr = data.corr()
    
    plt.figure(figsize=(10, 8))
    plt.imshow(corr, cmap='coolwarm', interpolation='none')
    plt.colorbar()
    plt.xticks(range(len(corr.columns)), corr.columns, rotation=90)
    plt.yticks(range(len(corr.columns)), corr.columns)
    plt.title('Correlation Matrix')
    plt.tight_layout()
    
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        plt.savefig(output_path)
        plt.close()
        return output_path
    else:
        plt.show()
        return None
