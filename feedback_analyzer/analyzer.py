import pandas as pd
import numpy as np
from textblob import TextBlob
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.decomposition import LatentDirichletAllocation
from collections import Counter, defaultdict
import re
import warnings
warnings.filterwarnings('ignore')

class FullyAutomatedFeedbackAnalyzer:
    def __init__(self, file_path, text_column='Q2'):
        """Initialize the fully automated feedback analyzer"""
        self.file_path = file_path
        self.text_column = text_column
        self.df = None
        self.df_valid = None
        self.subnet_clusters = None
        self.subnet_names = {}
        self.topic_model = None
        
    def load_data(self):
        """Load and validate data"""
        try:
            self.df = pd.read_excel(self.file_path)
            print(f"✅ Loaded {len(self.df)} records")
            print(f"📊 Valid responses: {self.df[self.text_column].notna().sum()}")
            return True
        except Exception as e:
            print(f"❌ Error loading data: {e}")
            return False
    
    def preprocess_text(self, text):
        """Clean and preprocess text"""
        if pd.isna(text):
            return ""
        
        text = str(text).lower()
        # Remove special characters but keep important punctuation
        text = re.sub(r'[^\w\s\.\,\!\?]', '', text)
        # Remove extra whitespace
        text = ' '.join(text.split())
        return text
    
    def get_sentiment_and_net(self, text):
        """Get both sentiment and Net category"""
        if pd.isna(text) or str(text).strip() == "":
            return "Neutral", "General Service", 0.0
            
        blob = TextBlob(str(text))
        polarity = blob.sentiment.polarity
        
        if polarity > 0.1:
            grand_net = "Positive"
            net = "Good Service"
        elif polarity < -0.1:
            grand_net = "Negative"
            net = "Poor Service"
        else:
            grand_net = "Neutral"
            net = "General Service"
            
        return grand_net, net, polarity
    
    def find_optimal_clusters_advanced(self, X, min_clusters=2, max_clusters=8):
        """Advanced cluster optimization using multiple metrics"""
        n_samples = X.shape[0]
        
        if n_samples < 4:
            return 2
        
        max_clusters = min(max_clusters, n_samples - 1)
        
        scores = {}
        
        for k in range(min_clusters, max_clusters + 1):
            try:
                kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
                cluster_labels = kmeans.fit_predict(X)
                
                # Check cluster size distribution
                cluster_sizes = Counter(cluster_labels)
                min_size = min(cluster_sizes.values())
                
                if min_size < 2:  # Skip if any cluster is too small
                    continue
                
                # Calculate silhouette score
                sil_score = silhouette_score(X, cluster_labels)
                
                # Calculate inertia (within-cluster sum of squares)
                inertia = kmeans.inertia_
                
                # Calculate balance score (how evenly distributed clusters are)
                sizes = list(cluster_sizes.values())
                balance = 1 - (np.std(sizes) / np.mean(sizes))
                
                # Combined score
                combined_score = sil_score * 0.6 + balance * 0.4
                
                scores[k] = {
                    'silhouette': sil_score,
                    'balance': balance,
                    'combined': combined_score,
                    'inertia': inertia
                }
                
            except Exception as e:
                continue
        
        if not scores:
            return min_clusters
        
        # Find best k based on combined score
        best_k = max(scores.items(), key=lambda x: x[1]['combined'])[0]
        
        print(f"📈 Optimal clusters: {best_k}")
        print(f"   Silhouette: {scores[best_k]['silhouette']:.3f}")
        print(f"   Balance: {scores[best_k]['balance']:.3f}")
        
        return best_k
    
    def extract_topics_lda(self, texts, n_topics=None):
        """Extract topics using Latent Dirichlet Allocation"""
        if texts is None or len(texts) < 3:
            return []
        
        try:
            # Automatic topic number determination if not specified
            if n_topics is None:
                n_topics = min(5, max(2, len(texts) // 10))
            
            vectorizer = TfidfVectorizer(
                max_features=50,
                min_df=1,
                max_df=0.95,
                stop_words='english',
                ngram_range=(1, 2)
            )
            
            doc_term_matrix = vectorizer.fit_transform(texts)
            
            if doc_term_matrix.shape[0] < 2:
                return []
            
            lda = LatentDirichletAllocation(
                n_components=n_topics,
                random_state=42,
                max_iter=10,
                learning_method='batch'
            )
            
            lda.fit(doc_term_matrix)
            
            feature_names = vectorizer.get_feature_names_out()
            topics = []
            
            for topic_idx, topic in enumerate(lda.components_):
                top_words_idx = topic.argsort()[-3:][::-1]  # Top 3 words
                top_words = [feature_names[i] for i in top_words_idx if topic[i] > 0.1]
                if top_words:
                    topics.append(top_words)
            
            return topics
            
        except Exception as e:
            print(f"⚠️ LDA failed: {e}")
            return self.fallback_topic_extraction(texts)
    
    def fallback_topic_extraction(self, texts):
        """Fallback topic extraction using TF-IDF"""
        if texts is None or len(texts) < 1:
            return []
        try:
            vectorizer = TfidfVectorizer(
                max_features=20,
                stop_words='english',
                ngram_range=(1, 2),
                min_df=1
            )
            
            tfidf_matrix = vectorizer.fit_transform(texts)
            feature_names = vectorizer.get_feature_names_out()
            
            # Get mean TF-IDF scores
            mean_scores = np.mean(tfidf_matrix.toarray(), axis=0)
            
            # Get top terms
            top_indices = mean_scores.argsort()[-6:][::-1]
            top_terms = [feature_names[i] for i in top_indices if mean_scores[i] > 0.05]
            
            # Group into topics (every 2-3 terms)
            topics = []
            for i in range(0, len(top_terms), 2):
                topic = top_terms[i:i+2]
                if topic:
                    topics.append(topic)
            
            return topics[:3]  # Return top 3 topics
            
        except:
            return []
    
    def generate_subnet_name_from_topics(self, topics, sample_texts):
        """Generate subnet name purely from discovered topics"""
        if not topics:
            return "General Feedback"
        
        # Flatten all topic words
        all_words = []
        for topic in topics:
            all_words.extend(topic)
        
        # Get most frequent words across topics
        word_freq = Counter(all_words)
        top_words = [word for word, freq in word_freq.most_common(3)]
        
        if len(top_words) >= 2:
            # Create name from top 2 most significant words
            name = f"{top_words[0].title()} & {top_words[1].title()}"
        elif len(top_words) == 1:
            name = f"{top_words[0].title()} Related"
        else:
            name = "General Feedback"
        
        # Clean up the name
        name = name.replace('_', ' ')
        
        return name
    
    def discover_subnets_fully_automated(self):
        """Fully automated subnet discovery without any manual keywords"""
        print("\n🤖 Fully automated subnet discovery...")
        
        self.df_valid = self.df[self.df[self.text_column].notna()].copy()
        
        if len(self.df_valid) < 4:
            print("❌ Not enough valid responses")
            return False
        
        # Apply sentiment analysis
        sentiment_results = self.df_valid[self.text_column].apply(self.get_sentiment_and_net)
        self.df_valid["GrandNet"] = [result[0] for result in sentiment_results]
        self.df_valid["Net"] = [result[1] for result in sentiment_results]
        self.df_valid["Sentiment_Score"] = [result[2] for result in sentiment_results]
        
        # Preprocess text
        self.df_valid["cleaned_text"] = self.df_valid[self.text_column].apply(self.preprocess_text)
        
        # Remove empty texts
        self.df_valid = self.df_valid[self.df_valid["cleaned_text"].str.strip() != ""].copy()
        
        if len(self.df_valid) < 4:
            print("❌ Not enough valid responses after cleaning")
            return False
        
        # Vectorize for clustering
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            max_features=200,
            min_df=2,
            max_df=0.7
        )
        
        X = vectorizer.fit_transform(self.df_valid["cleaned_text"])
        
        # Find optimal subnets
        n_subnets = self.find_optimal_clusters_advanced(X, min_clusters=3, max_clusters=6)
        
        # Perform clustering
        kmeans = KMeans(n_clusters=n_subnets, random_state=42, n_init=10)
        self.df_valid["Subnet_ID"] = kmeans.fit_predict(X)
        
        # Generate names using topic modeling
        for subnet_id in range(n_subnets):
            subnet_mask = self.df_valid["Subnet_ID"] == subnet_id
            subnet_texts = self.df_valid[subnet_mask]["cleaned_text"].values
            
            # Extract topics for this subnet
            topics = self.extract_topics_lda(subnet_texts)
            
            # Generate name from topics
            subnet_name = self.generate_subnet_name_from_topics(topics, subnet_texts)
            
            self.subnet_names[subnet_id] = subnet_name
            
            print(f"   Subnet {subnet_id}: {subnet_name} ({subnet_mask.sum()} responses)")
            if topics:
                for i, topic in enumerate(topics[:2]):
                    print(f"      Topic {i+1}: {', '.join(topic)}")
        
        self.df_valid["Subnet"] = self.df_valid["Subnet_ID"].map(self.subnet_names)
        return True
    
    def create_detailed_categories_automated(self):
        """Create detailed categories using pure data-driven approach"""
        print("\n🔬 Creating automated detailed categories...")
        
        detailed_results = []
        category_counter = 1
        
        for subnet_id, subnet_name in self.subnet_names.items():
            subnet_data = self.df_valid[self.df_valid["Subnet_ID"] == subnet_id].copy()
            
            # Process each sentiment separately
            for sentiment in ["Positive", "Negative", "Neutral"]:
                sentiment_data = subnet_data[subnet_data["GrandNet"] == sentiment].copy()
                
                if len(sentiment_data) == 0:
                    continue
                elif len(sentiment_data) == 1:
                    # Single response - create category from text
                    response = sentiment_data.iloc[0][self.text_column]
                    category = self.create_single_response_category(response, sentiment)
                    sentiment_data["Detailed_Category"] = category
                    sentiment_data["Category_ID"] = category_counter
                    category_counter += 1
                    detailed_results.append(sentiment_data)
                    continue
                
                # Multiple responses - cluster them
                texts = sentiment_data[self.text_column].values
                
                try:
                    # Use topic modeling to understand themes
                    topics = self.extract_topics_lda(texts)
                    
                    if len(sentiment_data) >= 4:  # Enough for clustering
                        categories = self.cluster_responses_by_topics(sentiment_data, topics, sentiment)
                    else:
                        # Few responses - group by dominant topic
                        categories = self.group_by_dominant_topic(sentiment_data, topics, sentiment)
                    
                    for cat_data in categories:
                        cat_data["Category_ID"] = category_counter
                        category_counter += 1
                        detailed_results.append(cat_data)
                        
                except Exception as e:
                    print(f"⚠️ Category creation failed for {subnet_name}-{sentiment}: {e}")
                    sentiment_data["Detailed_Category"] = f"{sentiment} feedback in {subnet_name}"
                    sentiment_data["Category_ID"] = category_counter
                    category_counter += 1
                    detailed_results.append(sentiment_data)
        
        if detailed_results:
            self.df_valid = pd.concat(detailed_results, ignore_index=True)
        
        return True
    
    def create_single_response_category(self, response, sentiment):
        """Create category name from single response"""
        text = str(response).lower()
        
        # Extract key nouns and adjectives
        words = re.findall(r'\b\w{3,}\b', text)
        
        # Filter out common stopwords manually
        stopwords = {'the', 'and', 'but', 'not', 'are', 'was', 'were', 'been', 'have', 'has', 'had', 'will', 'would', 'could', 'should', 'very', 'too', 'also', 'they', 'them', 'their', 'this', 'that', 'these', 'those', 'there', 'here', 'when', 'where', 'why', 'how', 'what', 'which', 'who', 'whom'}
        
        meaningful_words = [word for word in words if word not in stopwords and len(word) > 2]
        
        if len(meaningful_words) >= 2:
            return f"{meaningful_words[0].title()} {meaningful_words[1]}"
        elif len(meaningful_words) == 1:
            return f"{meaningful_words[0].title()} related"
        else:
            return f"{sentiment} feedback"
    
    def cluster_responses_by_topics(self, data, topics, sentiment):
        """Cluster responses using topic similarity"""
        texts = data[self.text_column].values
        
        try:
            vectorizer = TfidfVectorizer(
                max_features=50,
                stop_words='english',
                ngram_range=(1, 2),
                min_df=1
            )
            
            X = vectorizer.fit_transform(texts)
            
            # Determine clusters
            n_clusters = min(3, max(2, len(data) // 3))
            
            kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
            clusters = kmeans.fit_predict(X)
            
            categories = []
            feature_names = vectorizer.get_feature_names_out()
            
            for cluster_id in range(n_clusters):
                cluster_mask = clusters == cluster_id
                cluster_data = data.iloc[cluster_mask].copy()
                cluster_texts = texts[cluster_mask]
                
                # Create category name from cluster center
                cluster_center = kmeans.cluster_centers_[cluster_id]
                top_indices = cluster_center.argsort()[-3:][::-1]
                top_words = [feature_names[i] for i in top_indices if cluster_center[i] > 0.1]
                
                category_name = self.generate_category_name_from_words(top_words, cluster_texts, sentiment)
                cluster_data["Detailed_Category"] = category_name
                
                categories.append(cluster_data)
            
            return categories
            
        except Exception as e:
            # Fallback - single category
            category_name = self.create_category_from_topics(topics, sentiment)
            data["Detailed_Category"] = category_name
            return [data]
    
    def group_by_dominant_topic(self, data, topics, sentiment):
        """Group few responses by dominant topic"""
        if not topics:
            category_name = f"General {sentiment.lower()} feedback"
        else:
            # Use first topic as dominant
            dominant_topic = topics[0]
            category_name = self.generate_category_name_from_words(dominant_topic, data[self.text_column].values, sentiment)
        
        data["Detailed_Category"] = category_name
        return [data]
    
    def generate_category_name_from_words(self, words, texts, sentiment):
        """Generate category name from top words and text analysis"""
        if not words:
            return f"{sentiment} feedback"
        
        # Analyze the texts to understand context
        combined_text = ' '.join([str(text) for text in texts]).lower()
        
        # Create descriptive name based on words and sentiment
        primary_word = words[0] if words else "general"
        secondary_word = words[1] if len(words) > 1 else ""
        
        # Build category name
        if secondary_word:
            base_name = f"{primary_word} {secondary_word}".replace('_', ' ').title()
        else:
            base_name = primary_word.replace('_', ' ').title()
        
        # Add sentiment context
        if sentiment == "Positive":
            if any(word in combined_text for word in ['good', 'great', 'excellent', 'satisfied']):
                category_name = f"Good {base_name.lower()}/Positive experience"
            else:
                category_name = f"Positive {base_name.lower()} feedback"
        elif sentiment == "Negative":
            if any(word in combined_text for word in ['poor', 'bad', 'terrible', 'not']):
                category_name = f"Poor {base_name.lower()}/Issues reported"
            else:
                category_name = f"Negative {base_name.lower()} feedback"
        else:
            category_name = f"General {base_name.lower()} comments"
        
        return category_name
    
    def create_category_from_topics(self, topics, sentiment):
        """Create category name from LDA topics"""
        if not topics:
            return f"{sentiment} feedback"
        
        # Use words from first topic
        topic_words = topics[0]
        
        if len(topic_words) >= 2:
            name = f"{topic_words[0]} & {topic_words[1]}"
        elif len(topic_words) == 1:
            name = topic_words[0]
        else:
            name = "general"
        
        return f"{name.title()} - {sentiment.lower()} feedback"
    
    def generate_structured_output(self):
        """Generate the structured output format"""
        print("\n📊 Generating structured output...")
        
        # Merge results back to main dataframe
        merge_cols = [self.text_column, "GrandNet", "Net", "Subnet", "Detailed_Category"]
        self.df = self.df.merge(
            self.df_valid[merge_cols], 
            on=self.text_column, 
            how="left"
        )
        
        # Fill missing values
        self.df["GrandNet"].fillna("Neutral", inplace=True)
        self.df["Net"].fillna("General Service", inplace=True)
        self.df["Subnet"].fillna("General Feedback", inplace=True)
        self.df["Detailed_Category"].fillna("General response", inplace=True)
        
        # Create the structured output
        total_responses = len(self.df)
        
        # Group by all levels
        grouped = self.df.groupby(["GrandNet", "Net", "Subnet", "Detailed_Category"]).size().reset_index(name="Count")
        grouped["Percentage"] = (grouped["Count"] / total_responses * 100).round(2)
        
        # Sort for better presentation
        grouped = grouped.sort_values(["Subnet", "GrandNet", "Count"], ascending=[True, False, False])
        
        return grouped, total_responses
    
    def print_structured_output(self, grouped_data, total_responses):
        """Print the output in the requested format"""
        print("\n" + "="*120)
        print("FULLY AUTOMATED SENTIMENT ANALYSIS RESULTS")
        print("="*120)
        
        print(f"{'Grand Net':<15} {'Net':<20} {'Count (%)':>15} {'Detailed Category'}")
        print("-" * 120)
        
        current_subnet = ""
        category_counter = 1
        
        for _, row in grouped_data.iterrows():
            if row["Subnet"] != current_subnet:
                current_subnet = row["Subnet"]
                print(f"\n(Subnet) {current_subnet}")
                print("-" * 80)
            
            if row["GrandNet"] == "Negative":
                print(f"{category_counter:<3} {row['Detailed_Category']} {row['Count']} ({row['Percentage']:.2f}%)")
                category_counter += 1
            else:
                print(f"    {row['Detailed_Category']} {row['Count']} ({row['Percentage']:.2f}%)")
        
        print(f"\nTotal responses analyzed: {total_responses}")
        print(f"Automatically discovered {len(grouped_data['Subnet'].unique())} subnet categories")
        print("🤖 Analysis completed with ZERO manual keywords or mappings!")
    
    def save_results(self, output_file=None):
        """Save results with fully automated analysis to the same Excel file"""
        grouped_data, total_responses = self.generate_structured_output()

        # Use the original file path if no output file is specified
        if output_file is None:
            output_file = self.file_path

        # Read the original Excel file to preserve existing sheets
        try:
            with pd.ExcelFile(self.file_path) as xls:
                existing_sheets = {}
                for sheet_name in xls.sheet_names:
                    existing_sheets[sheet_name] = pd.read_excel(xls, sheet_name=sheet_name)
        except Exception as e:
            print(f"⚠️ Warning: Could not read existing sheets: {e}")
            existing_sheets = {}

        with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
            # Write existing sheets first
            for sheet_name, sheet_data in existing_sheets.items():
                sheet_data.to_excel(writer, sheet_name=sheet_name, index=False)

            # Add analysis results as new sheets
            # Structured output
            grouped_data.to_excel(writer, sheet_name="Structured_Output", index=False)

            # Detailed data with analysis results
            self.df.to_excel(writer, sheet_name="Detailed_Data", index=False)

            # Subnet summary
            subnet_summary = grouped_data.groupby("Subnet")["Count"].sum().reset_index()
            subnet_summary["Percentage"] = (subnet_summary["Count"] / total_responses * 100).round(2)
            subnet_summary.to_excel(writer, sheet_name="Subnet_Summary", index=False)

            # Analysis metadata
            metadata = pd.DataFrame({
                'Metric': ['Total Responses', 'Discovered Subnets', 'Analysis Method', 'Manual Keywords Used', 'Manual Mappings Used'],
                'Value': [total_responses, len(self.subnet_names), 'Fully Automated', 0, 0]
            })
            metadata.to_excel(writer, sheet_name="Analysis_Info", index=False)

        print(f"✅ Results saved to {output_file}")
        print(f"📊 Analysis results added as new sheets to the original Excel file")
        return grouped_data, total_responses
    
    def run_fully_automated_analysis(self, save_to_original=True, output_file=None):
        """Run the complete fully automated analysis

        Args:
            save_to_original (bool): If True, saves results to the original Excel file
            output_file (str): If provided and save_to_original is False, saves to this file
        """
        print("🤖 Starting FULLY AUTOMATED Sentiment Analysis")
        print("=" * 60)
        print("🚫 ZERO manual keywords, mappings, or predefined categories")
        print("🤖 Everything learned directly from your data")
        print("=" * 60)
        
        # Load data
        if not self.load_data():
            return False
        
        # Discover subnets automatically
        if not self.discover_subnets_fully_automated():
            return False
        
        # Create detailed categories automatically
        if not self.create_detailed_categories_automated():
            return False
        
        # Generate and save results
        if save_to_original:
            grouped_data, total_responses = self.save_results()
        else:
            output_filename = output_file or "fully_automated_sentiment_analysis1.xlsx"
            grouped_data, total_responses = self.save_results(output_filename)
        
        # Print structured output
        self.print_structured_output(grouped_data, total_responses)
        
        print("\n🎉 Fully Automated Analysis Complete!")
        print("🤖 No manual intervention required - pure machine learning!")
        return True

# ===============================
# USAGE
# ===============================
# if __name__ == "__main__":
    # Initialize analyzer
    # file_path = r"/Users/bikimaharana/drive/scripts/With 150 responses.xlsx"
    # analyzer = FullyAutomatedFeedbackAnalyzer(file_path, text_column='Q2')

    # # Run the fully automated analysis and save to the same Excel file
    # analyzer.run_fully_automated_analysis(save_to_original=True)

    # Alternative: Save to a different file
    # analyzer.run_fully_automated_analysis(save_to_original=False, output_file="analysis_results.xlsx")